"""Settings (~/.jarvis/config/config.toml) and API keys.

Read a setting with get("voice.name"). Change one with set_value("voice.name", "F2").
A blank value in the file means "not set", so the default is used (Kayra lesson).
"""

import getpass
import os
import subprocess
from pathlib import Path

import tomlkit

from jarvis.core import paths

# Every setting Jarvis knows, with its default. New steps add their own section here.
DEFAULTS = {
    "assistant": {"name": "Jarvis"},
    "user": {"name": ""},  # how Jarvis greets you; blank = your login name
    "safety": {"level": "task"},  # ask | task | free
    "voice": {"enabled": True, "name": "M1", "speed": 1.0, "steps": 4},  # steps: 2 fast, 4 normal, 8 best
    "log": {"level": "info"},  # debug | info | warning | error
    "stt": {"engine": "auto", "final_timeout_s": 1.2},  # auto = cloud, local if the cloud fails | cloud | local
    # ui.port: web UI on http://jarvis.localhost:<port> (a free one if busy); ui.chrome_profile: the Chrome
    # profile the "Open full web UI" button uses (D101)
    "ui": {"port": 8765, "chrome_profile": "Default"},
    # companion (v1.18, D102): the desktop character. enabled: show it at all; character jarvis | auren |
    # veyra | orb; bubble: the speech bubble; sleep_animation: breathe while faded/asleep (~6 % CPU);
    # idle_opacity: how faded it gets; fade_after_s / sleep_after_s: quiet seconds before fading / sleeping;
    # voice_follows: picking a character also picks its voice; calm: fewer, slower animations;
    # show_in_shares: screen shares and recordings see the character and bubble (off = a black box there)
    "companion": {"enabled": True, "character": "jarvis", "bubble": True, "sleep_animation": False,
                  "idle_opacity": 0.45, "fade_after_s": 12, "sleep_after_s": 240, "voice_follows": True,
                  "calm": False, "show_in_shares": False},
    # brain (v1.12, v1.14). enabled: any model brain at all; model haiku | sonnet; effort low | medium | high;
    # persona jarvis | plain; idle_minutes: the claude processes exit after this long unused (D47);
    # providers: who answers, tried in this order when one fails (claude, groq, local; D11);
    # sonnet_effort: for hard requests (T3); groq_model / local_model / local_url: the backup brains (D96);
    # classifier: reworded simple commands answered by the local model while it is loaded (T1a, v1.15)
    "brain": {"enabled": True, "model": "haiku", "effort": "low", "persona": "jarvis", "idle_minutes": 10,
              "providers": ["claude", "groq", "local"], "sonnet_effort": "medium",
              "groq_model": "openai/gpt-oss-120b", "local_model": "google/gemma-4-e4b",
              "local_url": "http://localhost:1234/v1", "classifier": True},
    # handsfree (v1.17): verify_voice = only your enrolled voice may act (python run.py enrol);
    # voice_accept / voice_reject: the speaker-check bands (see audio/voiceprint.py); follow_up_s: seconds
    # Jarvis keeps listening after an answer without the wake word (0 = off)
    "handsfree": {"verify_voice": True, "voice_accept": 0.55, "voice_reject": 0.40, "follow_up_s": 6},
    # privacy.screen_to_cloud: may a picture of your window go to Claude (Sonnet)? ask | always | never
    "privacy": {"screen_to_cloud": "ask"},
}

HEADER = """# Jarvis settings. Edit freely; comments are kept.
# A blank value ("") means "use the default".
"""


def load() -> dict:
    """Defaults merged with whatever the user set in config.toml."""
    merged = {section: dict(values) for section, values in DEFAULTS.items()}
    file = paths.config_file()
    if file.exists():
        for section, values in tomlkit.parse(file.read_text(encoding="utf-8")).unwrap().items():
            if not isinstance(values, dict):
                continue
            for key, value in values.items():
                if value != "":
                    merged.setdefault(section, {})[key] = value
    return merged


def get(key: str):
    """get("voice.name") -> "M1". Raises KeyError for an unknown setting."""
    section, name = _split(key)
    return load()[section][name]


def _split(key: str) -> tuple[str, str]:
    """'voice.name' -> ('voice', 'name'). Refuses anything that isn't exactly section.name."""
    if not isinstance(key, str) or key.count(".") != 1:
        raise KeyError(f"setting names look like section.name (e.g. voice.name), not {key!r}")
    section, name = key.split(".")
    return section, name


def set_value(key: str, value) -> None:
    """Change one setting in config.toml, keeping the rest of the file and its comments."""
    section, name = _split(key)
    if section not in DEFAULTS or name not in DEFAULTS[section]:
        raise KeyError(f"unknown setting {key!r}")
    file = paths.config_file()
    doc = tomlkit.parse(file.read_text(encoding="utf-8")) if file.exists() else tomlkit.document()
    if section not in doc:
        doc[section] = tomlkit.table()
    doc[section][name] = value
    paths.write_text_atomic(file, tomlkit.dumps(doc))


def write_default_file() -> bool:
    """Create config.toml with every default written out, if it does not exist yet."""
    file = paths.config_file()
    if file.exists():
        return False
    doc = tomlkit.parse(HEADER)
    for section, values in DEFAULTS.items():
        table = tomlkit.table()
        table.update(values)
        doc[section] = table
    paths.write_text_atomic(file, tomlkit.dumps(doc))
    return True


def user_name() -> str:
    """Your name for greetings: the setting user.name, else your login name with a capital letter."""
    return str(get("user.name") or getpass.getuser()).strip().capitalize()


def secret(name: str) -> str | None:
    """An API key, looked up in this order: environment, system keyring, secrets.env."""
    if os.environ.get(name):
        return os.environ[name]
    value = _from_keyring(name)
    if value:
        return value
    return _read_secrets_file(paths.secrets_file()).get(name)


def secrets_file_is_private() -> bool:
    """True if secrets.env is missing or readable only by you (0600)."""
    file = paths.secrets_file()
    return not file.exists() or (file.stat().st_mode & 0o077) == 0


def _from_keyring(name: str) -> str | None:
    """Look the key up in the system keyring (secret-tool). None if missing or no keyring."""
    try:
        result = subprocess.run(
            ["secret-tool", "lookup", "service", "jarvis", "key", name],
            capture_output=True, text=True, timeout=3, check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() or None


def _read_secrets_file(file: Path) -> dict[str, str]:
    """Read KEY=value lines from secrets.env (comments and blank lines ignored)."""
    values = {}
    if not file.exists():
        return values
    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values
