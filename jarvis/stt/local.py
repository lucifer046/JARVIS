"""Local speech-to-text: Parakeet TDT 0.6B v3 on the CPU (sherpa-onnx), the fallback when the cloud fails.

It costs ~1 GB of RAM while loaded, so it loads only when needed (cloud down, or stt.engine = local)
and unloads after UNLOAD_AFTER_S of not being used (D43). Decoding a whole turn takes ~100-200 ms.
"""

import tarfile
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np

from jarvis.core import log, paths

logger = log.get("stt")
NAME = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{NAME}.tar.bz2"  # 487 MB
UNLOAD_AFTER_S = 600
THREADS = 4


def model_dir() -> Path:
    """~/.jarvis/models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8."""
    return paths.folder("models") / NAME


def ensure_model(say=print) -> Path:
    """Download and unpack the model if it is missing (~487 MB). Returns its folder."""
    target = model_dir()
    if (target / "tokens.txt").exists():
        return target
    archive = paths.folder("cache") / f"{NAME}.tar.bz2"
    say(f"downloading the local speech model (~487 MB) from {URL}")
    urllib.request.urlretrieve(URL, archive)
    with tarfile.open(archive) as tar:
        tar.extractall(paths.folder("models"), filter="data")
    archive.unlink()
    return target


class Parakeet:
    """The local recogniser, loaded on first use and dropped again after a quiet period."""

    def __init__(self) -> None:
        """Nothing is loaded yet."""
        self.recognizer = None
        self.lock = threading.Lock()  # loading and decoding happen in worker threads
        self.last_used = 0.0
        self.load_ms: float | None = None

    @property
    def loaded(self) -> bool:
        """True while the model is in memory."""
        return self.recognizer is not None

    def load(self) -> None:
        """Load the model now (~2 s). Called from a worker thread, never on the event loop."""
        import sherpa_onnx

        with self.lock:
            if self.recognizer:
                return
            folder = ensure_model(logger.info)
            start = time.perf_counter()
            self.recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
                encoder=str(folder / "encoder.int8.onnx"), decoder=str(folder / "decoder.int8.onnx"),
                joiner=str(folder / "joiner.int8.onnx"), tokens=str(folder / "tokens.txt"),
                num_threads=THREADS, model_type="nemo_transducer")
            self.load_ms = round((time.perf_counter() - start) * 1000, 1)
            self.last_used = time.monotonic()  # a load ahead of need (F16) counts as use: not unloaded at once
            logger.info("local speech model loaded in %.0f ms", self.load_ms)

    def decode(self, pcm: bytes) -> str:
        """16 kHz 16-bit mono audio -> text. Loads the model first if needed."""
        self.load()
        samples = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
        with self.lock:
            stream = self.recognizer.create_stream()
            stream.accept_waveform(16000, samples)
            self.recognizer.decode_stream(stream)
            self.last_used = time.monotonic()
            return stream.result.text.strip()

    def unload_if_idle(self) -> bool:
        """Free the ~1 GB if the model hasn't been used for UNLOAD_AFTER_S. Returns True if it unloaded."""
        with self.lock:
            if self.recognizer and time.monotonic() - self.last_used > UNLOAD_AFTER_S:
                self.recognizer = None
                logger.info("local speech model unloaded after %d s idle", UNLOAD_AFTER_S)
                return True
        return False

