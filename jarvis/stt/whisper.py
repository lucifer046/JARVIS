"""The second ear: Groq Whisper large-v3 on the whole recording, its junk filter, and the referee (D132).

Every push-to-talk turn is heard by two engines:
- AssemblyAI streaming (cloud.py): live captions, the fast answer, but English only and weak on short clips.
- Groq Whisper large-v3 (this file): the whole recording, uploaded the moment the key is released (~0.4-0.9 s),
  language detected by itself, so Hindi and Hinglish are heard as words (asked for in Roman letters).

Use:  task = asyncio.create_task(transcribe(pcm, key, hints))   # at key release
      if need_second(cloud_text, confidence, audio_s): second = await task
      pick = choose(cloud_text, confidence, second)                # who is right (pure, no network)
      if pick.merge: text = await merge(cloud_text, second["text"], key) or pick.text
Whisper sometimes invents text on silence or noise ("Thanks for watching!"), repeats itself, or writes back the
prompt it was given: clean() removes those before anything acts on the text.
Idea borrowed from Voisu (MIT, on this PC), not its code.
"""

import asyncio
import io
import json
import re
import time
import wave
from dataclasses import dataclass
from difflib import SequenceMatcher

from jarvis.core import config, log

logger = log.get("stt")

URL = "https://api.groq.com/openai/v1/audio/transcriptions"
MODELS_URL = "https://api.groq.com/openai/v1/models"  # free to ask: the key check (F493)
KEY_NAME = "GROQ_API_KEY"
CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "whisper-large-v3"
# the small, fast model that merges two disagreeing transcripts. F129: llama-3.1-8b-instant is gone from Groq (404:
# every merge since 11-21 failed quietly and Groq's text was used); gpt-oss-20b with low reasoning answers in ~0.4 s
MERGE_MODEL = "openai/gpt-oss-20b"
CONFIDENT = 0.75  # default for stt.trust_above: AssemblyAI confidence at or above this = trust it without waiting
TINY_CLIP_S = 1.5  # clips this short are where AssemblyAI returned nothing 12 % of the time: always ask Groq too
AGREE = 0.85  # two transcripts this alike (0..1, by words) say the same thing
# F525 (12-21 18:42): on a 60 s request Groq wrote half the words AssemblyAI did (it dropped the whole second half and
# made "nothing else" into "Conecting"), and Groq-first acted on it. English with this many words or more from the
# cloud, where Groq has under this share of them, is a transcript cut short: the fuller one is used
CUT_SHORT_WORDS = 12
CUT_SHORT_SHARE = 0.6
PROMPT_CHARS = 700  # Whisper reads at most 224 tokens of prompt; ~700 characters stays under that
NO_SPEECH = 0.6  # a segment Whisper itself thinks is silence above this ...
LOW_LOGPROB = -1.0  # ... and is unsure of (average log-probability under this) is dropped

# A short example in the prompt makes Whisper write Hindi in Roman letters (Hinglish) instead of Devanagari.
STYLE = ("Hinglish in Roman letters: workspace 5 pe jao, WhatsApp kholo, awaaz badhao, gaana band karo, "
         "play tum hi ho song, search aashiqui 2 on YouTube.")  # song names too (11-21: "tum hi ho" was lost)

# Endings Whisper makes up from YouTube subtitles when there is silence or noise (stt.md, D132).
MADE_UP = ["thanks for watching", "thank you for watching", "please subscribe", "subscribe to my channel",
           "like and subscribe", "subtitles by", "subtitled by", "transcribed by", "amara.org",
           "see you in the next video", "don't forget to subscribe"]
# Text that talks to a model instead of to Jarvis is never acted on (a played video could say it).
TO_THE_MODEL = re.compile(r"\b(ignore (all |the )?(previous|prior|above) (instructions|prompts?)|system prompt"
                          r"|you are (now )?an? (ai|assistant|language model)|as an ai language model)\b", re.I)
# Letters a spoken English / Hindi / Hinglish sentence can have: Latin, Devanagari, digits, punctuation.
ODD_SCRIPT = re.compile(r"[^\x00-ɏऀ-ॿ -⁯₹ -ÿ]")


# ---------- the request ----------

def wav_bytes(pcm: bytes, rate: int = 16000) -> bytes:
    """16-bit mono PCM -> a WAV file in memory (what the upload needs)."""
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(pcm)
    return out.getvalue()


def prompt(hints: list[str] | tuple = ()) -> str:
    """The prompt Whisper gets: the word hints (names, apps, the words of Jarvis's open question) and the
    Hinglish example. Whisper uses it as "the text before this", so it spells those words that way."""
    text = STYLE
    for hint in dict.fromkeys(h.strip() for h in hints if h and h.strip()):
        if len(text) + len(hint) + 2 > PROMPT_CHARS:
            break  # the most important hints come first, so the tail is what gets cut
        text += f" {hint},"
    return text.rstrip(",")


async def transcribe(pcm: bytes, key: str, hints: list[str] | tuple = (), timeout: float = 4.0) -> dict:
    """Send the recording to Groq Whisper. Returns {text, language, ms, prompt, junk}: text already cleaned
    (junk says what was removed). Raises on any network or refusal problem (the caller then has only one ear).
    Hindi heard as "Urdu" comes back in Urdu letters, which the junk filter drops (11-21 09:45: "tum hi ho" was
    lost twice that way): such a turn is asked once more as Hindi. Devanagari is always written in Roman letters."""
    start = time.perf_counter()
    said = prompt(hints)
    data = await _ask(pcm, key, said, timeout)
    remember_hindi(keep_spoken(data))  # F126: so the voice can say these words in Hindi again
    raw = roman(keep_spoken(data))  # Hindi may come back in Devanagari; Jarvis's rules and searches use Roman
    text, junk = clean(raw, said)
    language = str(data.get("language") or "")
    global HINDI_TASK
    HINDI_TASK = None
    if language.lower() in HINDI_LIKE and junk != "letters from another script":
        # F129: asked for Roman letters, Whisper writes Hindi names as English words ("To He Is Aashiq's" for
        # "tu hi aashiqui"). The same recording asked as Hindi gives them in Devanagari: fetched in the background
        # (the turn doesn't wait), for the brain and the voice (hindi_heard())
        HINDI_TASK = asyncio.create_task(_hindi_script(pcm, key, said, timeout))
    if junk == "letters from another script" and language.lower() in HINDI_LIKE:
        again = await _ask(pcm, key, said, timeout, language="hi")
        remember_hindi(keep_spoken(again))
        raw = roman(keep_spoken(again))
        text, junk = clean(raw, said)
        junk = junk or "Urdu letters: asked again as Hindi"
    return {"text": text, "raw": raw, "language": language, "junk": junk,
            "ms": round((time.perf_counter() - start) * 1000, 1), "prompt": said}


HINDI_TASK: asyncio.Task | None = None  # F129: the last Hindi turn's Devanagari transcript, still arriving


async def _hindi_script(pcm: bytes, key: str, said: str, timeout: float) -> str:
    """The recording transcribed as Hindi: the Devanagari text ("" when it fails or has no Devanagari). Its words
    are remembered for the voice (remember_hindi)."""
    try:
        text = keep_spoken(await _ask(pcm, key, said, timeout, language="hi"))
    except Exception as error:  # only a help for names: a failure changes nothing else
        logger.info("Hindi transcript unavailable: %s", type(error).__name__)
        return ""
    if not re.search(r"[\u0900-\u097f]", text):
        return ""
    remember_hindi(text)
    return text


async def hindi_heard(wait_s: float = 1.2) -> str:
    """The last turn's words in Devanagari if it was Hindi, waiting at most wait_s for them; "" otherwise.
    Taken once: the next turn doesn't see this one's."""
    global HINDI_TASK
    task, HINDI_TASK = HINDI_TASK, None
    if task is None:
        return ""
    try:
        return await asyncio.wait_for(asyncio.shield(task), wait_s)
    except (TimeoutError, asyncio.CancelledError):
        return ""


async def _ask(pcm: bytes, key: str, said: str, timeout: float, language: str = "") -> dict:
    """One request to Groq Whisper (language "" = let it detect). Raises ConnectionError on a refusal."""
    import aiohttp

    form = aiohttp.FormData()
    form.add_field("file", wav_bytes(pcm), filename="turn.wav", content_type="audio/wav")
    fields = [("model", MODEL), ("response_format", "verbose_json"), ("temperature", "0"), ("prompt", said)]
    for name, value in fields + ([("language", language)] if language else []):
        form.add_field(name, value)
    return await _post(form, key, timeout)


async def _post(form, key: str, timeout: float) -> dict:
    """The one upload to Groq: the form and the key in, Groq's JSON out; ConnectionError on a refusal."""
    import aiohttp

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as http, \
            http.post(URL, data=form, headers={"Authorization": f"Bearer {key}"}) as response:
        if response.status in (401, 403):  # F493: a refused key is shown as not working in Settings → API keys
            config.key_refused(KEY_NAME, f"Groq refused the key ({response.status})")
        if response.status != 200:  # bad key, rate limit, file too short …: say which, in one line
            raise ConnectionError(f"Groq Whisper refused ({response.status}: {(await response.text())[:160]})")
        config.key_worked(KEY_NAME)
        return await response.json()


async def check_key(key: str, timeout: float = 8.0) -> str:
    """F493: Settings → API keys' Test button (and every save): one free request (the list of models) answers
    whether Groq takes this key. Returns "ok", "refused" or why it couldn't be checked; the answer is remembered."""
    import aiohttp

    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as http, \
                http.get(MODELS_URL, headers={"Authorization": f"Bearer {key}"}) as response:
            status = response.status
    except (TimeoutError, aiohttp.ClientError, OSError) as error:
        return f"couldn't reach Groq ({type(error).__name__})"
    if status in (401, 403):
        config.key_refused(KEY_NAME, f"Groq refused the key ({status})")
        return "refused"
    if status != 200:
        return f"Groq answered {status}"
    config.key_worked(KEY_NAME)
    return "ok"


async def transcribe_file(data: bytes, filename: str, key: str, timeout: float = 30) -> dict:
    """A recorded file (a WhatsApp voice note, .ogg) to Groq Whisper as it is: Groq reads ogg itself, so no
    conversion. Returns {text, raw, language, junk}: the text cleaned like a spoken turn, no word hints, and
    nothing remembered for the voice (it is somebody else's recording). Raises on a network or Groq problem."""
    import aiohttp

    form = aiohttp.FormData()
    form.add_field("file", data, filename=filename, content_type="audio/ogg" if filename.endswith(".ogg")
                   else "application/octet-stream")
    for name, value in [("model", MODEL), ("response_format", "verbose_json"), ("temperature", "0")]:
        form.add_field(name, value)
    answer = await _post(form, key, timeout)
    raw = roman(keep_spoken(answer))  # Hindi may come back in Devanagari; Roman letters like the chat's own words
    text, junk = clean(raw)
    return {"text": text, "raw": raw, "language": str(answer.get("language") or ""), "junk": junk}


# ---------- Devanagari in Roman letters ----------

HINDI_LIKE = {"hindi", "urdu", "hi", "ur", "marathi", "punjabi", "nepali"}  # how Whisper labels spoken Hindi
CONSONANTS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
                      "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h".split(),
                      strict=True))
WITH_NUKTA = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "r", "ढ": "rh", "फ": "f", "य": "y"}  # क़ ज़ फ़ …
VOWEL_SIGNS = dict(zip("ािीुूृेैोौॅॉ", "a i i u u ri e ai o au e o".split(), strict=True))
VOWELS = dict(zip("अआइईउऊऋएऐओऔऍऑ", "a aa i ee u oo ri e ai o au e o".split(), strict=True))
VIRAMA, NUKTA, MARKS = "्", "़", {"ं": "n", "ँ": "n", "ः": "h"}


def roman(text: str) -> str:
    """Devanagari -> Roman letters the way Hinglish is typed ("तुम ही हो" -> "tum hi ho"); other letters stay.
    A consonant carries "a" unless a vowel sign or virama follows. Hindi doesn't say every such "a": a word's last
    one is dropped ("तुम" -> "tum"), and so is one between a vowel and a consonant that has its own vowel (F125:
    "कितनी" -> "kitni", not "kitani"; "करना" -> "karna"). Good enough for commands, song names and captions; not a
    formal transliteration. The one converter: the Hinglish rules (brain/fastpath/hinglish.py) use it too."""
    return "".join(_roman_word(word) for word in re.split(r"(\s+)", text))


def _roman_word(word: str) -> str:
    """One word of roman(): letters as (kind, text) units, then the unspoken "a"s dropped.
    kind: c = consonant, a = its inherent "a", v = a written vowel, o = anything else."""
    units, i = [], 0
    while i < len(word):
        ch = word[i]
        if ch in CONSONANTS:
            nxt = word[i + 1] if i + 1 < len(word) else ""
            units.append(("c", WITH_NUKTA.get(ch, CONSONANTS[ch]) if nxt == NUKTA else CONSONANTS[ch]))
            if nxt == NUKTA:
                i, nxt = i + 1, (word[i + 2] if i + 2 < len(word) else "")
            if nxt not in VOWEL_SIGNS and nxt != VIRAMA:
                units.append(("a", "a"))
        elif ch in VOWEL_SIGNS:
            units.append(("v", VOWEL_SIGNS[ch]))
        elif ch in VOWELS:
            units.append(("v", VOWELS[ch]))
        elif ch in MARKS:
            units.append(("o", MARKS[ch]))
        elif "०" <= ch <= "९":  # Devanagari digits: "वर्कस्पेस ५" is workspace 5
            units.append(("o", str(ord(ch) - ord("०"))))
        elif ch in "।॥":  # the Hindi full stop
            units.append(("o", "."))
        elif ch not in (VIRAMA, NUKTA):
            units.append(("o", ch))
        i += 1
    # 1. the last "a" isn't said ("तुम" is "tum"), except in very short words ("न" stays "na")
    if len(units) > 2 and units[-1][0] == "a":
        units.pop()
    # 2. vowel, consonant, "a", consonant, vowel: that "a" isn't said either ("कितनी" = ki-t-ni). Only the first one
    # in a row is dropped (Hindi keeps every other one), and never in the word's first syllable.
    kinds = [kind for kind, _ in units]
    dropped = set()
    for j in range(2, len(units) - 2):
        if kinds[j] == "a" and kinds[j - 1] == "c" and kinds[j - 2] in "av" and j - 2 not in dropped \
                and kinds[j + 1] == "c" and kinds[j + 2] in "av" and j - 3 not in dropped:
            dropped.add(j)
    return "".join(letter for j, (_, letter) in enumerate(units) if j not in dropped)


HEARD: dict[str, str] = {}  # F126: Hindi words heard lately, English letters -> Devanagari ("shayri" -> "शायरी")
HEARD_MAX = 400  # the newest words only; a song name said today is what a reply will quote


def remember_hindi(text: str) -> None:
    """Note each Devanagari word Groq wrote with its English-letter spelling, so a reply that quotes it ("Searched
    YouTube for tu shayar hai …") can be spoken in Hindi (tts/hindi.py). Kept in memory only, never on disk."""
    for word in re.findall(r"[\u0900-\u097f]+", text):
        spelled = roman(word).lower()
        if spelled and spelled.isascii():
            HEARD.pop(spelled, None)
            HEARD[spelled] = word
    while len(HEARD) > HEARD_MAX:
        HEARD.pop(next(iter(HEARD)))


def keep_spoken(data: dict) -> str:
    """The transcript without the segments Whisper itself marks as probably silence (it invents text there)."""
    segments = data.get("segments")
    if not segments:
        return str(data.get("text") or "").strip()
    kept = [s.get("text", "") for s in segments
            if not (s.get("no_speech_prob", 0) > NO_SPEECH and s.get("avg_logprob", 0) < LOW_LOGPROB)]
    return " ".join(part.strip() for part in kept).strip()


# ---------- the junk filter ----------

def words(text: str) -> list[str]:
    """Lower-case words without punctuation (for comparing transcripts)."""
    return re.findall(r"[\wऀ-ॿ']+", text.lower())


def clean(text: str, prompt_text: str = "") -> tuple[str, str]:
    """Remove what Whisper makes up. Returns (text, why) where why is "" when nothing was removed.

    In order: made-up subtitle endings, a phrase repeated over and over (a decoding loop), letters from scripts
    nobody here speaks, text addressed to a model, and the prompt read back to us.
    """
    text = text.strip()
    if not text:
        return "", ""
    # 1. "Thanks for watching!" and friends: cut them off the end; if that was all, nothing was said
    low = text.lower()
    for phrase in MADE_UP:
        at = low.find(phrase)
        if at != -1:
            text = text[:at].rstrip(" .,!-")
            return clean(text, prompt_text)[0], f"made-up ending ({phrase})"
    # 2. a loop: the same 1-4 words five times or more in a row is a decoding loop, not speech
    tokens = words(text)
    for size in range(1, 5):
        for i in range(0, max(0, len(tokens) - size * 5 + 1)):
            piece = tokens[i:i + size]
            if all(tokens[i + k * size:i + (k + 1) * size] == piece for k in range(5)):
                return "", "repetition loop"
    # 3. Chinese, Cyrillic, Arabic … letters in a Hindi/English sentence: Whisper guessed a wrong language
    if ODD_SCRIPT.search(text):
        return "", "letters from another script"
    # 4. words to a model, not to Jarvis (a video or a page read aloud): never acted on
    if TO_THE_MODEL.search(text):
        return "", "text addressed to a model"
    # 5. the prompt read back: Whisper sometimes returns its own hints when it hears nothing. Only when the copied
    # stretch is at least half the prompt: "workspace 5 pe jao, WhatsApp kholo" is one of the prompt's examples
    # and also a real command (live check 11-21: it was dropped as a read-back)
    hint_words, prompt_flat = set(words(prompt_text)), " ".join(words(prompt_text))
    if hint_words and len(tokens) >= 4 and sum(t in hint_words for t in tokens) / len(tokens) > 0.9 \
            and SequenceMatcher(None, " ".join(tokens), prompt_flat).find_longest_match().size \
            >= max(25, len(prompt_flat) // 2):
        return "", "the prompt read back"
    return text, ""


# ---------- the referee ----------

@dataclass
class Pick:
    """The referee's decision: which text to act on, from which engine, and why (logged every turn)."""
    text: str
    engine: str  # "cloud", "groq", "both" (they agreed), "merged", or "" for nothing heard
    reason: str
    merge: bool = False  # the two disagree materially: ask the small model to merge them


def trusted(confidence: float | None) -> bool:
    """Is AssemblyAI's average word confidence high enough to act on without the second ear (stt.trust_above)?
    0.75 measured 2026-11-21: 0.8 would also have caught "ghana bantgar" (0.757) but delayed right English."""
    return confidence is not None and confidence >= float(config.get("stt.trust_above") or CONFIDENT)


def need_second(cloud_text: str, confidence: float | None, audio_s: float) -> bool:
    """Should this turn wait for Groq? No when AssemblyAI is confident on a clip that isn't tiny (the fast path:
    confident English turns are no slower than before). Yes when it heard nothing, is unsure, or the clip is tiny."""
    if not cloud_text.strip():
        return True
    if not trusted(confidence):
        return True
    return audio_s < TINY_CLIP_S


def alike(a: str, b: str) -> float:
    """How alike two transcripts are, by their words (0 = nothing shared, 1 = the same words)."""
    return SequenceMatcher(None, words(a), words(b)).ratio()


def choose(cloud_text: str, confidence: float | None, second: dict | None) -> Pick:
    """Decide which transcript to act on (rules first, no model): see hearing-upgrade.md "Referee".

    second: what transcribe() returned, or None when Groq failed or wasn't asked.
    """
    cloud_text = cloud_text.strip()
    groq = (second or {}).get("text", "").strip()
    language = (second or {}).get("language", "").lower()
    # 1. only one engine heard anything
    if not groq:
        return Pick(cloud_text, "cloud" if cloud_text else "", "only the cloud heard words" if cloud_text
                    else "neither engine heard words")
    if not cloud_text:
        return Pick(groq, "groq", "the cloud heard nothing")
    # 2. not English: AssemblyAI only knows English, so its text is a sound-alike guess
    if language and language not in ("english", "en"):
        return Pick(groq, "groq", f"Groq heard {language}")
    # 3. they agree: keep the cloud's text when it is confident (its names come from the keyterms), else Groq's
    if alike(cloud_text, groq) >= AGREE:
        if trusted(confidence):
            return Pick(cloud_text, "both", "both agree")
        return Pick(groq, "both", "both agree; the cloud was unsure")
    # 4. one is the other with words missing (clipped first or last words, "to 40"): keep the fuller one;
    #    but a stray one- or two-letter sound ("k close whatsapp") is noise, not a missed word: keep the shorter
    a, b = words(cloud_text), words(groq)
    if len(a) != len(b):
        short, long_ = (a, b) if len(a) < len(b) else (b, a)
        if " ".join(short) in " ".join(long_):
            extra = [w for w in long_ if w not in short]
            fuller = long_ if any(len(w) > 2 for w in extra) else short
            if fuller is b:
                return Pick(groq, "groq", "the cloud missed words" if fuller is long_ else "a stray sound")
            return Pick(cloud_text, "cloud", "Groq missed words" if fuller is long_ else "a stray sound")
    # 5. a real disagreement: a confident cloud wins; otherwise the small model merges (Groq's text if it can't)
    if trusted(confidence):
        return Pick(cloud_text, "cloud", "they disagree; the cloud was confident")
    return Pick(groq, "groq", "they disagree; merging", merge=True)


def choose_groq_first(cloud_text: str, confidence: float | None, second: dict | None, known=None) -> Pick:
    """The referee when Groq is the main ear (stt.primary = groq, owner's choice 2026-11-21): Groq's text wins
    (it hears Hindi and Hinglish; AssemblyAI only knows English and turned "tum hi ho" into "tumhel"), except
    when Groq heard nothing or clearly guessed a wrong language on short English: "yes go through them" came back
    as Polish "Jest głód rudy", "no, skip" as Spanish. Then AssemblyAI's text is used.
    known: text -> is it a command Jarvis knows (a rule)? When they disagree and only AssemblyAI's words are one,
    AssemblyAI's are used (F102, 11-21 16:34: "turn off screen share" vs Groq's "Don't open screen share.")."""
    cloud_text = cloud_text.strip()
    groq = (second or {}).get("text", "").strip()
    language = (second or {}).get("language", "").lower()
    if not groq:
        return Pick(cloud_text, "cloud" if cloud_text else "", "Groq heard nothing; the cloud's text" if cloud_text
                    else "neither engine heard words")
    if not cloud_text:
        return Pick(groq, "groq", "the cloud heard nothing")
    same = alike(cloud_text, groq)
    if same >= AGREE:
        return Pick(groq, "both", "both agree")
    if language in HINDI_LIKE:
        # F123 (11-22 22:47): "battery kitni hai?" lost to AssemblyAI's "battery" (a known command). AssemblyAI only
        # knows English, so when Groq heard Hindi its words win, command or not. (F129: a merge with AssemblyAI's
        # sounds was tried and dropped: on 5 real turns it threw away Hindi 3 times. Hindi names come from the
        # Devanagari transcript instead, hindi_heard().)
        return Pick(groq, "groq", f"Groq heard {language}; the cloud only knows English")
    if len(words(cloud_text)) >= CUT_SHORT_WORDS and len(words(groq)) < CUT_SHORT_SHARE * len(words(cloud_text)):
        return Pick(cloud_text, "cloud", "Groq's text is much shorter; the cloud's is fuller")  # F525
    if known is not None and known(cloud_text) and not known(groq):
        return Pick(cloud_text, "cloud", "only the cloud's words are a known command")
    if language and language not in HINDI_LIKE | {"english", "en"} and same < 0.5:
        return Pick(cloud_text, "cloud", f"Groq guessed {language}; the cloud's text")
    return Pick(groq, "groq", f"Groq first ({language or 'language unknown'})")


async def merge(cloud_text: str, groq_text: str, key: str, timeout: float = 1.2) -> str | None:
    """Ask a small, fast model to merge two transcripts of the same recording, using ONLY their words (Voisu's
    rule: no added words). Returns None when it fails, is too slow, or adds a word (then Groq's text is used)."""
    import aiohttp

    instructions = ("Two speech recognisers heard the same short voice command. Write the single most likely "
                    "sentence the speaker said, using ONLY words that appear in A or B. Keep Hindi words in Roman "
                    "letters. Do not translate, explain or add anything. Reply with the sentence only.")
    body = {"model": MERGE_MODEL, "temperature": 0, "max_tokens": 400, "reasoning_effort": "low",
            "include_reasoning": False,  # its thinking isn't needed back, only the sentence
            "messages": [{"role": "system", "content": instructions},
                         {"role": "user", "content": f"A: {cloud_text}\nB: {groq_text}"}]}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as http, \
                http.post(CHAT_URL, data=json.dumps(body), headers={"Authorization": f"Bearer {key}",
                                                                    "Content-Type": "application/json"}) as response:
            if response.status != 200:  # F129: say why, once a turn (a missing model failed silently for a day)
                logger.info("transcript merge refused (%s): %s", response.status, (await response.text())[:120])
                return None
            merged = (await response.json())["choices"][0]["message"]["content"].strip().strip('"')
    except (TimeoutError, aiohttp.ClientError, OSError, KeyError, IndexError, ValueError) as error:
        logger.info("transcript merge unavailable: %s", type(error).__name__)
        return None
    allowed = set(words(cloud_text)) | set(words(groq_text))
    if not merged or any(word not in allowed for word in words(merged)):
        return None  # it invented a word: a merge may only choose between what was heard
    return merged


async def finish_later(task: asyncio.Task) -> dict | None:
    """Wait for a Groq request whose answer is only logged (the fast path acted already). None on failure."""
    try:
        return await task
    except Exception:  # only for the measurement log: a failure here changes nothing the owner sees
        return None
