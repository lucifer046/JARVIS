"""The one logger. Writes to ~/.jarvis/logs/jarvis.log (and the terminal) with secrets hidden.

Use:  from jarvis.core import log;  logger = log.get("stt");  logger.info("heard %r", text)
"""

import logging
import re
import sys
from logging.handlers import RotatingFileHandler

from jarvis.core import paths

# Things that look like API keys or tokens are replaced with "***" before anything is written.
_SECRET_PATTERNS = [
    re.compile(r"\b(sk|gsk|pk|rk)[-_][A-Za-z0-9_\-]{12,}"),
    re.compile(r"(?i)\b(api[_-]?key|token|secret|password)(\s*[=:]\s*)(\S+)"),
]
_FORMAT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"


class _HideSecrets(logging.Filter):
    """Logging filter that runs `redact` on every message before it is written anywhere."""
    def filter(self, record: logging.LogRecord) -> bool:
        """Replace the message with its redacted text (args are merged in first)."""
        record.msg = redact(record.getMessage())
        record.args = None
        return True


def redact(text: str) -> str:
    """Hide anything that looks like a key or password."""
    text = _SECRET_PATTERNS[0].sub("***", text)
    return _SECRET_PATTERNS[1].sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)


def setup(level: str = "info", to_file: bool = True, to_console: bool = True) -> None:
    """Configure logging once, at program start. Calling it again replaces the old setup."""
    root = logging.getLogger("jarvis")
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()
    root.setLevel(level.upper())
    root.propagate = False
    handlers: list[logging.Handler] = []
    if to_file:
        paths.log_file().parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        handlers.append(RotatingFileHandler(paths.log_file(), maxBytes=1_000_000, backupCount=5))
    if to_console:
        handlers.append(logging.StreamHandler(sys.stderr))
    for handler in handlers:
        handler.setFormatter(logging.Formatter(_FORMAT))
        handler.addFilter(_HideSecrets())
        root.addHandler(handler)
    if to_file:
        paths.log_file().chmod(0o600)


def get(subsystem: str) -> logging.Logger:
    """A logger tagged with the part of Jarvis it belongs to, e.g. get("tts")."""
    return logging.getLogger(f"jarvis.{subsystem}")
