"""Sentence embeddings on the CPU (D66, v1.24): text -> a vector, so "my roll number is 42" and "my roll no. is
42" are recognised as the same thing. Used by long-term memory (actions/memory.py); shared later by the browser's
semantic matching.

    vector("my roll number")          -> list of floats (unit length)
    similarity("a", "b")              -> 0..1
    model_ready() / ensure_model()    -> is the model on disk / download it (python setup.py does this)

The model is all-MiniLM-L6-v2 (int8 ONNX, 23 MB, pinned), run with onnxruntime, with a small WordPiece tokenizer
written here (its vocab.txt), so no extra library. Until the model is on disk, a built-in fallback is used:
character 3-gram vectors (hashing), which catch same-subject sentences well enough; `engine()` says which.
The model loads once and stays loaded: `warm()` loads it in a background thread when Jarvis starts (F460), so the
first voice turn doesn't stall the main loop loading it (~0.1-0.3 s); nothing is downloaded at import or in a turn.
"""

import hashlib
import math
import re
import threading
import unicodedata
from pathlib import Path

from jarvis.core import log, paths

logger = log.get("embed")

REPO, REVISION = "sentence-transformers/all-MiniLM-L6-v2", "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
FILES = {"model.onnx": "onnx/model_quint8_avx2.onnx", "vocab.txt": "vocab.txt"}  # local name -> file in the repo
MAX_TOKENS = 128  # longer text is cut (memories are a sentence or two)
FALLBACK_DIM = 512  # size of the hashed 3-gram vectors
_LOCK = threading.Lock()
_MODEL: dict = {"session": None, "vocab": None}


# ---------- the model files ----------

def model_dir() -> Path:
    """~/.jarvis/models/minilm-l6 (Jarvis's models folder)."""
    return paths.folder("models") / "minilm-l6"


def model_ready() -> bool:
    """Are both model files on disk?"""
    return all((model_dir() / name).is_file() for name in FILES)


def ensure_model(say=print) -> Path:
    """Download the pinned model (23 MB) if it isn't there yet. Called by setup.py, never during a turn."""
    if model_ready():
        return model_dir()
    from huggingface_hub import hf_hub_download

    folder = model_dir()
    folder.mkdir(parents=True, exist_ok=True)
    say(f"Downloading the memory model ({REPO}, 23 MB)…")
    for local, remote in FILES.items():
        got = Path(hf_hub_download(REPO, remote, revision=REVISION))
        (folder / local).write_bytes(got.read_bytes())
    return folder


def engine() -> str:
    """"minilm" when the model is on disk, else "ngram" (the built-in fallback)."""
    return "minilm" if model_ready() else "ngram"


# ---------- the WordPiece tokenizer (BERT uncased) ----------

def _basic(text: str) -> list[str]:
    """Lower case, accents removed, split on spaces and around punctuation (BERT's basic tokenizer)."""
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.findall(r"\w+|[^\w\s]", text)


def _wordpiece(word: str, vocab: dict[str, int]) -> list[int]:
    """Greedy longest-match pieces of one word ("roll" -> [roll], "bhaiya" -> [b, ##ha, ##iya]); [UNK] if none."""
    pieces, start = [], 0
    while start < len(word):
        end = len(word)
        while end > start:
            piece = word[start:end] if start == 0 else "##" + word[start:end]
            if piece in vocab:
                pieces.append(vocab[piece])
                break
            end -= 1
        if end == start:
            return [vocab["[UNK]"]]
        start = end
    return pieces


def tokens(text: str, vocab: dict[str, int]) -> list[int]:
    """[CLS] pieces… [SEP], cut to MAX_TOKENS."""
    ids = [piece for word in _basic(text) for piece in _wordpiece(word, vocab)][:MAX_TOKENS - 2]
    return [vocab["[CLS]"], *ids, vocab["[SEP]"]]


# ---------- vectors ----------

def _load() -> None:
    """Load the ONNX model and its vocabulary once (thread-safe)."""
    with _LOCK:
        if _MODEL["session"] is not None:
            return
        import onnxruntime

        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2  # small model: two threads leave the rest for the mic and the voice
        _MODEL["session"] = onnxruntime.InferenceSession(str(model_dir() / "model.onnx"), options,
                                                         providers=["CPUExecutionProvider"])
        lines = (model_dir() / "vocab.txt").read_text(encoding="utf-8").splitlines()
        _MODEL["vocab"] = {line: i for i, line in enumerate(lines)}
        logger.info("memory model loaded (%s)", REPO)


def warm() -> None:
    """Load the model now, if it is on disk. main.py runs this in a background thread at start (F460: loading it
    inside the first voice turn blocked the event loop for 100-200 ms). A failure is logged; vector() falls back."""
    if not model_ready():
        return
    try:
        _load()
    except Exception as error:  # a broken model file must never stop Jarvis from starting
        logger.warning("memory model unavailable, using the built-in fallback: %s", error)


def _minilm(text: str) -> list[float]:
    """MiniLM: mean of the token vectors (attention-masked), then unit length (sentence-transformers' recipe)."""
    import numpy as np

    _load()
    ids = tokens(text, _MODEL["vocab"])
    feed = {"input_ids": np.array([ids], dtype=np.int64), "attention_mask": np.ones((1, len(ids)), dtype=np.int64),
            "token_type_ids": np.zeros((1, len(ids)), dtype=np.int64)}
    names = {i.name for i in _MODEL["session"].get_inputs()}
    output = _MODEL["session"].run(None, {k: v for k, v in feed.items() if k in names})[0][0]
    mean = output.mean(axis=0)
    norm = float(np.linalg.norm(mean)) or 1.0
    return [float(x) / norm for x in mean]


# filler words carry no meaning for the fallback ("my", "is" made "my bike is red" match "what is my roll number")
STOPWORDS = set("a an the is are was were be my me i you your we our it its this that of to in on at for and or "
                "what when where who which how do does did can could would should will please jarvis".split())


def _ngram(text: str) -> list[float]:
    """Fallback: hashed character 3-grams of the lower-cased content words (filler words left out), unit length."""
    vec = [0.0] * FALLBACK_DIM
    for word in [w for w in re.findall(r"\w+", text.lower()) if w not in STOPWORDS]:
        padded = f" {word} "
        for i in range(len(padded) - 2):
            slot = int(hashlib.blake2b(padded[i:i + 3].encode(), digest_size=4).hexdigest(), 16) % FALLBACK_DIM
            vec[slot] += 1.0
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def vector(text: str) -> list[float]:
    """The embedding of `text` (MiniLM when on disk, else the n-gram fallback; see engine())."""
    if model_ready():
        try:
            return _minilm(text)
        except Exception as error:  # a broken model file must never break memory: fall back, say so once
            logger.warning("memory model unavailable, using the built-in fallback: %s", error)
    return _ngram(text)


def cosine(a: list[float], b: list[float]) -> float:
    """Similarity of two unit vectors of the same engine (0 when the sizes differ: different engines)."""
    if len(a) != len(b):
        return 0.0
    return max(0.0, sum(x * y for x, y in zip(a, b, strict=True)))


def similarity(a: str, b: str) -> float:
    """How alike two texts are, 0..1."""
    return cosine(vector(a), vector(b))
