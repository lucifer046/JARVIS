"""Hinglish for the instant rules (D132): Hindi words -> the English commands the rules already know.

    romanise("व्हाट्सऐप खोलो")                        -> "vhatsaaip kholo"
    english("WhatsApp kholo")                         -> "open whatsapp"
    parts("workspace 5 pe jao aur wahan WhatsApp open karo")
                                                      -> ["go to workspace 5", "open whatsapp"]
The speech engines may write Hindi in Devanagari or in Roman letters; romanise() makes it Roman first. Then a
short table of common verbs ("kholo" = open, "band karo" = close, "pe jao" = go to …) rewrites each part into
English. Nothing here guesses: the orchestrator only uses the result when EVERY part is a known rule; anything
else goes to Claude exactly as it was said (Claude understands Hinglish; no translation step).
"""

import re

from jarvis.stt.whisper import roman as romanise  # the one Devanagari -> Roman converter (speech layer)

# ---------- Hinglish -> English commands ----------

def _loose(word: str) -> str:
    """One spelling for the many ways a Hindi word is written in Roman letters ("aawaaz" = "awaz" = "avaaj")."""
    word = word.lower().replace("aa", "a").replace("ee", "i").replace("oo", "u").replace("w", "v").replace("z", "j")
    return re.sub(r"(.)\1+", r"\1", word)


def _phrase(alternatives: str) -> str:
    """'kholo|khol do' -> a regex for those phrases written loosely, matched as whole words."""
    options = sorted((" ".join(_loose(w) for w in alt.split()) for alt in alternatives.split("|")),
                     key=len, reverse=True)  # the longest first, so "band kar do" wins over "band"
    return "(?:" + "|".join(re.escape(option) for option in options) + ")"


_NUMBERS = {"ek": "1", "do": "2", "teen": "3", "tin": "3", "char": "4", "chaar": "4", "panch": "5",
            "paanch": "5", "chhe": "6", "chhah": "6", "che": "6", "saat": "7", "sat": "7", "aath": "8", "ath": "8",
            "nau": "9", "das": "10", "dus": "10"}
# App names as Devanagari spells them, after romanise() and _loose() ("क्रोम" -> "krom" -> chrome)
_NAMES = {"vhatsaip": "whatsapp", "vhatsap": "whatsapp", "vatsap": "whatsapp", "vhatsep": "whatsapp",
          "krom": "chrome", "yutyub": "youtube", "spotifai": "spotify", "jimel": "gmail", "telegram": "telegram"}
_FILLER = {_loose(w) for w in "wahan vahan wahaan udhar idhar yahan there bhi zara jara na yaar please jaldi "
           "abhi".split()}
_SPLIT = re.compile(r"\s+(?:aur phir|aur fir|uske baad|and then|aur|phir|fir|then|and)\s+")
_GO = _phrase("pe jao|par jao|pe jaao|pe chalo|par chalo|mein jao|me jao|pe switch karo|par switch karo|"
              "pe le chalo|kholo|khol do|pe ja|par ja")
_WORKSPACE = _phrase("workspace|work space|varkaspes|varkspes|vorkaspes|desktop|deskatop")
_OPEN = _phrase("kholo|khol do|khol|open karo|open kar do|open kardo|opan karo|opan kar do|chalu karo|"
                "chalu kar do|start karo|shuru karo")
_CLOSE = _phrase("band karo|band kar do|band kardo|bandh karo|bandh kar do|close karo|close kar do|hatao|"
                 "hata do|band")
_PLAY = _phrase("chalao|chala do|bajao|baja do|play karo|play kar do|lagao|laga do")
_MUSIC = _phrase("gana|gaana|music|song|video")
_STOP = _phrase("band karo|band kar do|roko|rok do|bandh karo|pause karo|ruko")
_LOUDER = _phrase("badhao|badha do|barhao|barha do|tez karo|tej karo|upar karo|up karo|zyada karo|jyada karo")
_QUIETER = _phrase("kam karo|kam kar do|dheere karo|dhire karo|dhima karo|neeche karo|down karo|ghatao")
_SOUND = _phrase("awaaz|awaz|aavaaz|avaaj|volume|sound")
# screen peek (v1.32, D177): "workspace 2 ka screenshot bhejo", "dusre workspace pe kya chal raha hai"
_ORDINALS = {_loose(w): n for n, words in {"1": "pehla pehle pahla pahle", "2": "dusra dusre doosra doosre",
                                             "3": "teesra teesre tisra tisre", "4": "chautha chauthe"}.items()
             for w in words.split()}
_SHOT = _phrase("screenshot|screen shot|skrinshot|skrin shot|photo|picture|tasveer|tasvir|foto")
_SEND = _phrase("bhejo|bhej do|bhej|dikhao|dikha do|send karo|send kar do|share karo|share kar do|do")
_HAPPEN = _phrase("kya chal raha hai|kya ho raha hai|kya chal rha hai|kya ho rha hai")
_ON = _phrase("pe|par|mein|me")
_SCREEN = _phrase("screen|scrin|skrin")


def english(part: str) -> str:
    """One Hinglish command -> the English command the rules know; English (or unknown) text comes back
    unchanged (the rules then decide whether it is a command at all)."""
    every = re.findall(r"[\w']+", romanise(part).lower())
    tokens = [t for t in every if _loose(t) not in _FILLER]  # "wahan", "zara" … only matter to the patterns
    if not tokens:
        return " ".join(every)
    loose = " ".join(_loose(t) for t in tokens)
    # screen peek before the workspace switch (as in the English rules): "workspace 2 ka screenshot bhejo"
    if peek := _peek(loose):
        return peek
    # workspaces first, as in the English rules (Kayra bug B2): "workspace paanch pe jao"
    if found := re.fullmatch(rf"{_WORKSPACE} (\S+) {_GO}", loose):
        number = _NUMBERS.get(found.group(1), found.group(1))
        return f"go to workspace {number}"
    if re.fullmatch(rf"{_SOUND} {_LOUDER}", loose):
        return "volume up"
    if re.fullmatch(rf"{_SOUND} {_QUIETER}", loose):
        return "volume down"
    if re.fullmatch(rf"{_MUSIC} {_STOP}", loose):
        return "pause music"
    if re.fullmatch(rf"(?:agla|next) {_MUSIC}(?: {_PLAY})?", loose):
        return "next song"
    for verb, template in ((_OPEN, "open {}"), (_CLOSE, "close {}"), (_PLAY, "play {}")):
        if found := re.fullmatch(rf"(.+?) {verb}", loose):
            count = len(found.group(1).split())  # the object, in its original (not loosened) spelling
            return template.format(" ".join(_NAMES.get(_loose(t), t) for t in tokens[:count]))
    return " ".join(every)  # no Hinglish command: the words as they were (English keeps "there", "please" …)


def _peek(loose: str) -> str:
    """A screen peek in Hinglish -> the English rule's words, or '' (D177)."""
    def number(word: str) -> str:
        """'do' / 'dusre' / '2' -> '2'."""
        return _NUMBERS.get(word) or _ORDINALS.get(word) or word

    which = rf"(?:{_WORKSPACE} (\S+)|(\S+) {_WORKSPACE})"  # "workspace do" or "dusre workspace"
    if found := re.fullmatch(rf"{which} (?:ka|ki|ke) {_SHOT} {_SEND}", loose):
        return f"send me a screenshot of workspace {number(found.group(1) or found.group(2))}"
    if found := re.fullmatch(rf"{which} {_ON} {_HAPPEN}", loose):
        return f"what's happening on workspace {number(found.group(1) or found.group(2))}"
    if re.fullmatch(rf"(?:{_SCREEN} (?:ka|ki) )?{_SHOT} {_SEND}", loose):
        return "send me a screenshot"
    if re.fullmatch(rf"{_SCREEN} {_ON} {_HAPPEN}", loose):
        return "what's happening on my screen"
    return ""


def parts(text: str) -> list[str]:
    """Split a request into its commands ("X aur Y", "X and then Y"; at most 3) and turn each into English."""
    pieces = [p for p in _SPLIT.split(romanise(text).strip().lower()) if p.strip()]
    if not 1 <= len(pieces) <= 3:
        return []
    return [english(piece) for piece in pieces]
