"""How text is said: code, tags, symbols, maths, links and file names in the words a person would use (F282).

    spoken("Put it in a <script> block")   -> "Put it in a script block"
    spoken("if a === b")                   -> "if a triple equals b"
    spoken("see https://example.com/x")    -> "see example dot com"
    spoken("in the call, 21:47 to 22:00")  -> "in the call, nine forty-seven PM to ten PM"

Voice.synth (supertonic.py and phonon.py, D237) calls this on every clause, so whatever wrote the words (Claude, a
rule, a nudge) is said the same way. Only the sound changes: captions, the Chat page and the reader keep the text as
written. Ordinary sentences come back unchanged. The steps run in order: decorative letters as plain ones (F322),
longer things next (a link, a tag), single symbols last.
"""

import re
import unicodedata

# ---------- whole pieces: links, tags, calls ----------

URL = re.compile(r"\b(?:https?://|www\.)(?:www\.)?([\w-]+(?:\.[\w-]+)+)(?::\d+)?(?:/[^\s,;)]*[^\s,;).?!])?/?")
EMAIL = re.compile(r"\b([\w.+-]+)@([\w-]+(?:\.[\w-]+)+)\b")
# ~/a/b/c.log: only its last part is said
FILE_PATH = re.compile(r"(?<![\w/])(?:~|\.{1,2})?/(?:[\w.@+-]+/)+([\w.@+-]*\w)/?")
# the same without a start: several folders, or a file with an ending ("logs/trace.json"); a home folder's own child
INNER_PATH = re.compile(r"(?<![\w/])(?:[\w@+-]+/)+([\w@+-]+\.[A-Za-z]\w{0,4})\b|(?<![\w/])(?:[\w@+-]+/){2,}([\w@+-]+)")
HOME_CHILD = re.compile(r"\b(Documents|Downloads|Desktop|Pictures|Videos|Music)/([\w@+-]+)")
GENERIC = re.compile(r"(?<=\w)<(\w+)>")  # List<String>
TAG = re.compile(r"<(/?)([A-Za-z][\w-]*)((?:\s+[\w:@.-]+(?:=(?:\"[^\"]*\"|'[^']*'|[^\s>]+))?)*)\s*/?>")
PLURAL = re.compile(r"(?<=\w)\(s\)")  # option(s)
EMPTY_CALL = re.compile(r"\b(\w+)\(\)(\s+(?:method|function|hook|call|callback)\b)?")
CALL = re.compile(r"\b([A-Za-z]\w*)(?:\(([^()\[\]]*)\)|\[([^()\[\]]*)\])")  # f(x), E[X], resolve("Matched")
FRACTION = re.compile(r"\\d?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}")
ROOT = re.compile(r"\\sqrt\s*\{([^{}]*)\}")

# ---------- clock times (F353) ----------

# F353 (12-07 22:01): "While you were in the call on Meet, 22:00 to 22:01" came out as odd sounds, not times: the
# voice can't read a colon time. 9:05, 21:47, "9:00 PM", "9:00 a.m."; never a part of 00:12:34 (a duration).
CLOCK = re.compile(r"(?<![\d:.])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])(?:\s?([AaPp])\.?\s?[Mm]\b\.?)?")
ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
        "seventeen eighteen nineteen").split()
TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty"}


def _number(n: int) -> str:
    """0-59 in words: 7 -> 'seven', 47 -> 'forty-seven'."""
    if n < 20:
        return ONES[n]
    tens, ones = divmod(n, 10)
    return TENS[tens] + (f"-{ONES[ones]}" if ones else "")


def _clock(found: re.Match) -> str:
    """'21:47' -> 'nine forty-seven PM', '22:00' -> 'ten PM', '9:05 am' -> 'nine oh five AM' (a twelve-hour clock,
    as people say it)."""
    hour, minute, mark = int(found.group(1)), int(found.group(2)), found.group(3)
    if mark:  # written with AM / PM: the hour is already on a twelve-hour clock
        half = "AM" if mark.lower() == "a" else "PM"
    else:
        half = "AM" if hour < 12 else "PM"
    hour = hour % 12 or 12
    minutes = "" if minute == 0 else f" oh {ONES[minute]}" if minute < 10 else f" {_number(minute)}"
    return f"{ONES[hour]}{minutes} {half}"


# ---------- words for symbols ----------

SHORT = [(r"\be\.g\.", "for example"), (r"\bi\.e\.", "that is"), (r"\bvs\.?(?=\s)", "versus")]
LATEX = {"times": "times", "cdot": "times", "le": "less than or equal to", "leq": "less than or equal to",
         "ge": "greater than or equal to", "geq": "greater than or equal to", "ne": "not equal to",
         "neq": "not equal to", "approx": "approximately", "infty": "infinity", "sum": "sum of", "int": "integral of",
         "to": "to", "rightarrow": "to", "pm": "plus or minus", "left": "", "right": ""}
# tried in this order: "===" before "==", "=>" before "=" and ">"
OPERATORS = [("!==", "not triple equals"), ("===", "triple equals"), ("!=", "not equal to"), ("==", "double equals"),
             ("=>", "arrow"), ("->", "to"), (">=", "greater than or equal to"), ("<=", "less than or equal to"),
             ("&&", "and"), ("||", "or"), ("≥", "greater than or equal to"), ("≤", "less than or equal to"),
             ("≠", "not equal to"), ("≈", "approximately"), ("→", "to"), ("×", "times"), ("÷", "divided by"),
             ("±", "plus or minus"), ("∞", "infinity"), ("√", "square root of"), ("∑", "sum of"), ("∈", "in")]
# these only between spaces (or after one): a hyphen, a path or markdown uses them otherwise
SPACED = [("=", "equals"), ("<", "less than"), (">", "greater than"), ("+", "plus"), ("*", "times"),
          ("&", "and")]
MONEY = {"₹": "rupees", "$": "dollars", "€": "euros", "£": "pounds"}
# a file's or a library's ending, letter by letter ("main.py" is not "main pie")
ENDINGS = {"py": "P Y", "js": "J S", "ts": "T S", "css": "C S S", "html": "H T M L", "md": "M D", "pdf": "P D F",
           "json": "jason", "sh": "S H", "csv": "C S V", "png": "P N G", "jpg": "J P G", "xml": "X M L", "sql": "S Q L"}
EMOJI = re.compile("[\U0001f300-\U0001faff\u2600-\u27bf\ufe0f]")
# F322 (12-04 19:29): WhatsApp group names in decorative letters ("𝑷𝒖𝒃𝒍𝒊𝒄", "ɴᴏʀᴛʜᴡɪɴᴅ") made Supertonic refuse the
# whole sentence and Phonon babble for 45 s. The maths letters and full-width letters have plain forms (NFKC); the
# small capitals don't, so they are listed
FANCY = re.compile("[\U0001d400-\U0001d7ff\uff01-\uff5e\u1d00-\u1d2b\ua730-\ua7ff\u0262\u026a\u0274\u0280"
                   "\u028f\u0299\u029c\u029f]")
SMALL_CAPS = str.maketrans("ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘꞯʀꜱᴛᴜᴠᴡʏᴢ", "abcdefghijklmnopqrstuvwyz")


def _tag(found: re.Match) -> str:
    """'<script setup>' -> 'script setup tag', '</script>' -> 'closing script tag', '<div class="x">' -> 'div tag'
    (a tag's values are never read out; a word alone, like setup, is part of what it is called)."""
    closing, name, rest = found.groups()
    extra = rest.split() if rest and "=" not in rest else []
    return " ".join([*(["closing"] if closing else []), name.replace("-", " "), *extra, "tag"])


def _call(found: re.Match) -> str:
    """'f(X)' -> 'f of X' (maths), 'resolve("Matched")' -> 'resolve with Matched', 'df["a"]' -> 'df a' (code)."""
    name, inside = found.group(1), found.group(2) if found.group(2) is not None else found.group(3)
    inside = re.sub(r"(?<![=!<>])=(?![=>])", " equals ", inside.strip().replace('"', "").replace("'", ""))
    link = " of " if len(name) == 1 else " with " if found.group(2) is not None else " "
    return f"{name}{link}{inside}" if inside else name


def _ending(found: re.Match) -> str:
    """'.py' -> ' dot P Y', after a name or alone; 'Node.js' drops the dot, as people say it."""
    name, ending = found.group(1) or "", found.group(2)
    said = ENDINGS.get(ending.lower(), ending)
    if ending.lower() == "js" and name[:1].isupper():  # a library: "Node JS"
        return f"{name} {said}"
    return f"{name} dot {said}" if name else f"dot {said}"


def spoken(text: str) -> str:
    """The text as it should be said. Ordinary sentences are returned unchanged."""
    said = text
    # 0. decorative letters as plain ones (F322); NFKC only on those, so Hindi and accents stay as written
    if FANCY.search(said):
        said = FANCY.sub(lambda m: unicodedata.normalize("NFKC", m.group()).translate(SMALL_CAPS), said)
    # 1. markdown and maths marks that only format
    said = re.sub(r"(?m)^\s*(?:#{1,6}|[-•])\s+", "", said.replace("`", ""))
    said = re.sub(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", r"\2", said)
    said = re.sub(r"(?<![\w*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\w*])", r"\1", said)
    said = ROOT.sub(r"square root of \1", FRACTION.sub(r"\1 over \2", said))
    said = re.sub(r"\\([A-Za-z]+)", lambda m: LATEX.get(m.group(1), m.group(1)), said)
    for mark, name in MONEY.items():  # before a formula's dollars are dropped
        said = re.sub(rf"{re.escape(mark)}\s?(\d[\d,]*(?:\.\d+)?)", rf"\1 {name}", said)
    said = re.sub(r"\$+", "", said)
    for pattern, words in SHORT:
        said = re.sub(pattern, words, said)
    said = CLOCK.sub(_clock, said)  # F353: before the symbol steps, which would eat the colon
    # 2. links, addresses and paths: what a person would name, not every character
    said = URL.sub(lambda m: m.group(1).replace(".", " dot "), said)
    said = EMAIL.sub(lambda m: f"{m.group(1).replace('.', ' dot ')} at {m.group(2).replace('.', ' dot ')}", said)
    said = FILE_PATH.sub(r"\1", said)
    said = INNER_PATH.sub(lambda m: m.group(1) or m.group(2), said)
    said = HOME_CHILD.sub(r"\2 in \1", said)
    # 3. tags, then calls from the inside out ("E[f(X)]")
    said = TAG.sub(_tag, GENERIC.sub(r" of \1", said))
    said = re.sub(r"\btag (?=(?:tags?|blocks?|sections?|elements?)\b)", "", said)
    said = PLURAL.sub("s", said)
    said = EMPTY_CALL.sub(lambda m: m.group(1) + (m.group(2) or " function"), said)
    for _ in range(3):  # a call in a call in a call is as deep as speech goes
        said = CALL.sub(_call, said)
    # 4. names: languages, files, camelCase, snake_case, a.b.c
    said = re.sub(r"\b([A-Za-z])\+\+", r"\1 plus plus", said)
    said = re.sub(r"\b([CF])#", r"\1 sharp", said)
    said = re.sub(r"(?<![\w.])(\w[\w-]*)?\.(py|js|ts|css|html|md|pdf|json|sh|csv|png|jpg|xml|sql|vue|log|txt|toml)\b",
                  _ending, said)
    said = re.sub(r"(?<=[A-Za-z]{2})\.(?=[A-Za-z]{2})", " dot ", said)
    said = re.sub(r"(?<=\w)_+(?=\w)", " ", said)
    said = re.sub(r"\b([a-z]{2,})((?:[A-Z][a-z0-9]+)+)\b",
                  lambda m: m.group(1) + re.sub(r"(?=[A-Z])", " ", m.group(2)), said)
    # 5. single symbols
    said = re.sub(r"\^2\b|²", " squared", said)
    said = re.sub(r"\^3\b|³", " cubed", said)
    said = re.sub(r"\^\{?(\w+)\}?", r" to the power \1", said)
    for symbol, words in OPERATORS:
        said = said.replace(symbol, f" {words} ")
    for symbol, words in SPACED:
        said = re.sub(rf"(?<=\s){re.escape(symbol)}(?=\s)", words, said)
    said = re.sub(r"(?<=\d) / (?=\d)", " divided by ", said)
    said = re.sub(r"(?<=\w) / (?=\w)", ", ", said)
    said = re.sub(r"(?<=\d)\s?%", " percent", said)
    said = re.sub(r"#(?=\d)", "number ", said)
    said = re.sub(r"\band/or\b", "and or", said)
    said = re.sub(r"\b([A-Za-z]{2,})/(?=[A-Za-z]{2,}\b)", r"\1 or ", said)
    # 6. what is left of the marks says nothing
    said = EMOJI.sub("", re.sub(r"[<>{}\[\]|\\#*~]|(?<!\w)_+|_+(?!\w)", " ", said))
    if said == text:
        return text
    said = re.sub(r"\s+([,.;:!?)])", r"\1", " ".join(said.split()))
    return re.sub(r"\(\s+", "(", said).strip()
