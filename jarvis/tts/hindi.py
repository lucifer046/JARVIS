"""Hindi in Jarvis's voice (F120, D156): which parts of a clause the Hindi voice says, and Hinglish made speakable.

    pieces("ठीक है, WhatsApp खोल दिया")     -> [("ठीक है,", "hi"), ("WhatsApp", "en"), ("खोल दिया", "hi")]
    for_speech("theek hai, WhatsApp khol diya") -> "ठीक है, WhatsApp खोल दिया"
    for_speech("Send this to the group")        -> unchanged (English stays English)
    for_speech("Here is your song Saiyaara")     -> "Here is your song सैयारा" (a song word of 4+ letters)
    for_speech("Playing tu shayar hai main teri shayri") -> "Playing तू शायर है मैं तेरी शायरी" (F126)

Words come from three places: common Hindi words (STRONG / WEAK), words common in song and film names
(SONG_WORDS), and the Hindi words the user just said (LEARNED, filled from what Groq heard in Devanagari).

Supertonic 3 speaks Hindi only when given Devanagari and lang="hi"; given Hinglish ("khol diya") with lang="en"
it reads the words as English and the speech comes out garbled. So before a clause is rendered: known Hinglish
words are written in Devanagari (for the voice only: the screen keeps English letters), then the clause is cut
into Devanagari and English runs, each said by the right language. Runs in the synthesis worker thread (D59):
it is a table lookup, well under a millisecond, and never touches the event loop.

Nothing is guessed: a word is changed only inside a run of at least two table words that has one clearly Hindi
word ("hai", "nahi", "karo" …); once a clause has such a run, a lone clearly Hindi word in it changes too. A
single song word or just-heard word of 4+ letters that isn't English ("Saiyaara") is changed on its own. Words
that are also English ("to", "the", "main", "do", "ho") change only next to clearly Hindi ones, so "Send it to the
group" is left alone. Unknown words stay as they are.
"""

import re

# ---------- the Hinglish -> Devanagari table (for speech only) ----------

# Clearly Hindi: never an English word. One of these must be in a run before anything is changed.
STRONG = {
    "hai": "है", "hain": "हैं", "nahi": "नहीं", "nahin": "नहीं", "kya": "क्या", "kyun": "क्यों", "kyon": "क्यों",
    "kaise": "कैसे", "kaisa": "कैसा", "kaisi": "कैसी", "theek": "ठीक", "thik": "ठीक", "accha": "अच्छा",
    "achha": "अच्छा", "acha": "अच्छा", "haan": "हाँ", "aap": "आप", "aapka": "आपका", "aapki": "आपकी",
    "aapke": "आपके", "tum": "तुम", "tumhara": "तुम्हारा", "mera": "मेरा", "meri": "मेरी", "mere": "मेरे",
    "karo": "करो", "karna": "करना", "kiya": "किया", "kiye": "किए", "diya": "दिया", "diye": "दिए", "raha": "रहा",
    "rahi": "रही", "rahe": "रहे", "hoon": "हूँ", "hun": "हूँ", "tha": "था", "thi": "थी", "gaya": "गया",
    "gayi": "गई", "gaye": "गए", "aaj": "आज", "abhi": "अभी", "bhi": "भी", "wala": "वाला", "vala": "वाला",
    "wali": "वाली", "vali": "वाली", "wale": "वाले", "vale": "वाले", "ekdam": "एकदम", "ekadam": "एकदम",
    "bahut": "बहुत", "bohot": "बहुत", "bhai": "भाई", "bhaiya": "भैया", "yaar": "यार", "yeh": "ये", "woh": "वो",
    "koi": "कोई", "kuch": "कुछ", "kab": "कब", "kahan": "कहाँ", "yahan": "यहाँ", "wahan": "वहाँ", "vahan": "वहाँ",
    "phir": "फिर", "aur": "और", "lekin": "लेकिन", "mein": "में", "ko": "को", "ka": "का", "ki": "की", "ke": "के",
    "se": "से", "liye": "लिए", "kar": "कर", "khol": "खोल", "kholo": "खोलो", "bhejo": "भेजो", "bhej": "भेज",
    "dekho": "देखो", "dekh": "देख", "baat": "बात", "kaam": "काम", "khun": "ख़ून", "khoon": "ख़ून",
    "kharab": "ख़राब", "kharaba": "ख़राब", "sahi": "सही", "galat": "ग़लत", "chalo": "चलो", "jao": "जाओ",
    "aao": "आओ", "batao": "बताओ", "bolo": "बोलो", "suno": "सुनो", "samajh": "समझ", "pata": "पता",
    "chahiye": "चाहिए", "sakta": "सकता", "sakte": "सकते", "sakti": "सकती", "wapas": "वापस", "jaldi": "जल्दी",
    "matlab": "मतलब", "shukriya": "शुक्रिया", "dhanyavaad": "धन्यवाद", "namaste": "नमस्ते", "kaun": "कौन",
    "kitna": "कितना", "karke": "करके", "karta": "करता", "karte": "करते", "hota": "होता", "hoga": "होगा",
    "hogi": "होगी", "jayega": "जाएगा", "jaega": "जाएगा", "pe": "पे", "tak": "तक", "logon": "लोगों",
    "sab": "सब", "kal": "कल", "ji": "जी",
}
# Also English words: changed only inside a run that has a STRONG word ("kya main", "theek to hai").
WEAK = {"to": "तो", "the": "थे", "main": "मैं", "do": "दो", "ho": "हो", "hi": "ही", "par": "पर", "na": "ना",
        "de": "दे", "ye": "ये", "vo": "वो", "wo": "वो", "log": "लोग", "band": "बंद", "hum": "हम", "mat": "मत"}

# Words common in Hindi song and film names (F126): "tu", "teri", "dil" … are clearly Hindi in a quoted title.
SONG_WORDS = {
    "tu": "तू", "tera": "तेरा", "teri": "तेरी", "tere": "तेरे", "dil": "दिल", "pyaar": "प्यार", "pyar": "प्यार",
    "ishq": "इश्क़", "mohabbat": "मोहब्बत", "yaad": "याद", "shayar": "शायर", "shayari": "शायरी", "shayri": "शायरी",
    "zindagi": "ज़िंदगी", "sanam": "सनम", "jaana": "जाना", "raat": "रात", "aankhen": "आँखें", "chand": "चाँद",
    "saiyaara": "सैयारा", "saiyara": "सैयारा", "kesariya": "केसरिया", "kesriya": "केसरिया", "humsafar": "हमसफ़र",
    "hamsafar": "हमसफ़र", "tujhe": "तुझे", "mujhe": "मुझे", "tumhe": "तुम्हें", "dilbar": "दिलबर", "mahi": "माही",
    "sajna": "सजना", "jaan": "जान", "naina": "नैना", "barsaat": "बरसात", "safar": "सफ़र", "khwab": "ख़्वाब",
    "dard": "दर्द", "rishta": "रिश्ता", "kahani": "कहानी", "dekha": "देखा", "milna": "मिलना", "bina": "बिना",
}
LEARNED: dict[str, str] = {}  # Hindi words just heard from the user (services/speaking.py fills it from stt)
# A heard Hindi word that is also an English word (or a WEAK word) counts only as WEAK: never Hindi on its own
ENGLISH = {"a", "i", "in", "is", "it", "on", "or", "so", "no", "go", "me", "we", "he", "be", "us", "an", "at", "of",
           "up", "as", "by", "if", "my", "am", "are", "can", "man", "bar", "car", "her", "him", "his", "had", "has",
           "say", "see", "sun", "fun", "run", "ran", "bin", "pan", "tan", "ban", "mail", "baat"}

_WORD = re.compile(r"[A-Za-z]+|[^A-Za-z]+")  # words and everything between them (spaces, punctuation)


def for_speech(text: str) -> str:
    """Hinglish runs -> Devanagari, so the Hindi voice can say them; everything else is returned unchanged."""
    tokens = _WORD.findall(text)
    words = [i for i, token in enumerate(tokens) if token[0].isalpha()]
    out = list(tokens)
    run: list[int] = []
    # song words and words just heard are Hindi too, but only Hindi grammar words (STRONG) or two of them together
    # make the English-looking words next to them Hindi ("the bina file" stays English around "bina")
    english = ENGLISH | WEAK.keys()
    strong = {**{w: d for w, d in LEARNED.items() if w not in english}, **SONG_WORDS, **STRONG}
    weak = {**{w: d for w, d in LEARNED.items() if w in english}, **WEAK}
    for index in words + [None]:
        known = index is not None and tokens[index].lower() in strong.keys() | weak.keys()
        # a run is broken by an unknown word, or by a sentence end between two words
        joined = run and index is not None and not re.search(r"[.!?]", tokens[index - 1])
        if known and (not run or joined):
            run.append(index)
            continue
        hindi_words = [i for i in run if tokens[i].lower() in strong]
        if len(run) >= 2 and (len(hindi_words) >= 2 or any(tokens[i].lower() in STRONG for i in run)):
            for i in run:
                out[i] = strong.get(tokens[i].lower()) or weak[tokens[i].lower()]
        run = [index] if known else []
    # a title of one word ("Saiyaara", "Kesariya"): a song word or a word just heard, 4+ letters, never English
    titles = {w: d for w, d in {**LEARNED, **SONG_WORDS}.items() if len(w) >= 4 and w not in english}
    out = [titles.get(token.lower(), out[i]) if token[0].isalpha() and token == out[i] else out[i]
           for i, token in enumerate(tokens)]
    if out != tokens:  # the clause is Hindi: a lone clearly-Hindi word in it ("… vibe hai") is Hindi too
        out = [strong.get(token.lower(), token) if token[0].isalpha() and token == out[i] else out[i]
               for i, token in enumerate(tokens)]
    return "".join(out)


# ---------- which language says which part ----------

def _is_hindi(ch: str) -> bool:
    """A Devanagari letter or sign (U+0900-U+097F)."""
    return "ऀ" <= ch <= "ॿ"


def pieces(text: str) -> list[tuple[str, str]]:
    """Cut a clause into (text, "hi" | "en") runs: Devanagari words go to the Hindi voice, the rest to English.
    Spaces and punctuation stay with the run before them; a clause in one language is one piece."""
    runs: list[tuple[str, str]] = []
    for token in re.findall(r"\S+\s*", text.strip()):
        letters = [ch for ch in token if ch.isalpha()]
        if not letters and runs:  # a lone dash or number: keep it with what came before
            runs[-1] = (runs[-1][0] + token, runs[-1][1])
            continue
        lang = "hi" if any(_is_hindi(ch) for ch in token) else "en"
        if runs and runs[-1][1] == lang:
            runs[-1] = (runs[-1][0] + token, lang)
        else:
            runs.append((token, lang))
    return [(piece.strip(), lang) for piece, lang in runs if piece.strip()]
