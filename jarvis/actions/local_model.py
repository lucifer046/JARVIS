"""Local-model control (v1.26 part 4): which LM Studio model is loaded, load or unload one, and how fast it is.

    localmodel.status {}        "Gemma 4 E4B is loaded (it can see images). Also downloaded: Qwen3.5 9B."
    localmodel.load   {name}    "load qwen": unloads every other model first (an 8 GB GPU can't hold two 8-9B
                                models: LM Studio refused in Kayra's tests), then loads it and checks it is loaded
    localmodel.unload {name?}   unloads every model (or only the one named): the GPU memory is free again
    localmodel.speed  {}        two tiny requests to the loaded model; the second is the warm number (tokens a second)

Everything goes through LM Studio's own `lms` command (an argument list, a timeout) and its local server; nothing
here costs money or leaves the computer. Without LM Studio installed every action says "unavailable". Loading a
model other than brain.local_model is allowed, but Jarvis's local backup brain and the T1a classifier use only
brain.local_model, so the answer says when they are off because of it.
"""

import json
import re
import shutil
import time
import urllib.request
from pathlib import Path

from jarvis.actions.registry import Spec, register
from jarvis.core import config
from jarvis.hands import tools

LIST_S = 20  # seconds for `lms ls` / `lms ps` (the first call may start LM Studio's background service)
LOAD_S = 240  # loading 6 GB into the GPU can take a while on a cold disk
SPEED_S = 60  # one speed request at most
SPEED_PROMPT = "Count from 1 to 40, numbers only, separated by spaces."
POST = None  # tests put a fake here: (url, body dict, timeout) -> the parsed JSON reply


# ---------- LM Studio ----------

def lms() -> str:
    """The `lms` program: on PATH, else where LM Studio installs it. Unavailable when LM Studio isn't installed."""
    found = shutil.which("lms")
    if found:
        return found
    # the daemon's PATH (systemd) usually lacks ~/.lmstudio/bin, where LM Studio puts it
    fallback = Path.home() / ".lmstudio" / "bin" / "lms"
    if fallback.is_file():
        return str(fallback)
    raise tools.Unavailable("local-model control is unavailable: LM Studio's lms command isn't installed")


def _json(args: list[str], timeout: float = LIST_S) -> list[dict]:
    """Run an `lms … --json` listing and return its rows ([] for an empty or odd answer)."""
    text = tools.read([lms(), *args, "--json"], timeout=timeout)
    try:
        rows = json.loads(text[text.find("["):]) if "[" in text else []  # skip a "Starting service…" line
    except ValueError:
        return []
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def downloaded() -> list[dict]:
    """The chat models (not embedding models) on disk: [{key, name, vision}]."""
    return [{"key": str(row.get("modelKey") or row.get("path") or ""),
             "name": str(row.get("displayName") or row.get("modelKey") or ""), "vision": bool(row.get("vision"))}
            for row in _json(["ls"]) if row.get("type") == "llm"]


def loaded() -> list[str]:
    """The keys of the models loaded now."""
    return [str(row.get("modelKey") or row.get("identifier") or row.get("path") or "") for row in _json(["ps"])]


def _named(key: str, models: list[dict]) -> str:
    """A model's display name ("Gemma 4 E4B"), with "(it can see images)" when it reads pictures."""
    model = next((m for m in models if m["key"] == key), None)
    if model is None:
        return key
    return model["name"] + (" (it can see images)" if model["vision"] else "")


def _backup_note(key: str) -> str:
    """A line when the model now loaded isn't the one Jarvis's local backup brain uses (brain.local_model)."""
    mine = str(config.get("brain.local_model") or "")
    if not mine or key == mine:
        return ""
    return f" Jarvis's local backup brain uses {mine}, so it stays off until that model is loaded again."


# ---------- the actions ----------

def _status(_args: dict) -> str:
    """What is loaded, whether it reads images, and what else is downloaded."""
    models, now = downloaded(), loaded()
    others = [m["name"] for m in models if m["key"] not in now]
    rest = f" Also downloaded: {', '.join(others)}." if others else ""
    if not now:
        return "No local model is loaded." + (f" Downloaded: {', '.join(others)}." if others else
                                              " None is downloaded either.")
    return " and ".join(_named(key, models) for key in now) + (" are" if len(now) > 1 else " is") + " loaded." + rest


def pick(name: str, models: list[dict]) -> dict:
    """The one downloaded model the spoken name means ("qwen", "gemma 4"). LookupError when none or several fit."""
    words = re.findall(r"[a-z0-9]+", name.lower().replace("local model", ""))
    fits = [m for m in models if words and all(w in f"{m['key']} {m['name']}".lower() for w in words)]
    if len(fits) == 1:
        return fits[0]
    names = ", ".join(m["name"] for m in (fits or models)) or "none"
    raise LookupError(f"Which one: {names}?" if fits else f"I have no local model called {name!r}. Downloaded: {names}")


def _load(args: dict) -> str:
    """Unload every other model, load the chosen one, and check it is really loaded."""
    models = downloaded()
    model = pick(str(args.get("name") or ""), models)
    now = loaded()
    if model["key"] in now and len(now) == 1:
        return f"{_named(model['key'], models)} is already loaded."
    if now:  # 8 GB of GPU memory: one 8-9B model at a time
        tools.change([lms(), "unload", "--all"], timeout=LIST_S)
    tools.change([lms(), "load", model["key"], "-y"], timeout=LOAD_S)
    gone = f"Unloaded {', '.join(_named(k, models).split(' (')[0] for k in now)}. " if now else ""
    return f"{gone}Loaded {_named(model['key'], models)}.{_backup_note(model['key'])}"


def _check_load(args: dict, _result) -> bool:
    """verify: the chosen model is loaded now (LM Studio's own list)."""
    try:
        return pick(str(args.get("name") or ""), downloaded())["key"] in loaded()
    except (LookupError, RuntimeError):
        return False


def _unload(args: dict) -> str:
    """Unload every model, or only the one named ("unload qwen")."""
    models, now = downloaded(), loaded()
    if args.get("name"):
        key = pick(str(args["name"]), models)["key"]
        if key not in now:
            return f"{_named(key, models).split(' (')[0]} isn't loaded."
        tools.change([lms(), "unload", key], timeout=LIST_S)
        now = [key]
    elif not now:
        return "No local model was loaded."
    else:
        tools.change([lms(), "unload", "--all"], timeout=LIST_S)
    return f"Unloaded {', '.join(_named(k, models).split(' (')[0] for k in now)}: the GPU memory is free."


def _post(url: str, body: dict, timeout: float) -> dict:
    """One JSON POST to the local server (tests replace it through POST)."""
    if POST is not None:
        return POST(url, body, timeout)
    request = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return json.loads(answer.read())


def _speed(_args: dict) -> str:
    """Two short requests with thinking off; the second (warm) gives the tokens a second."""
    now = loaded()
    if not now:
        raise LookupError("no local model is loaded: say \"load gemma\" first")
    url = str(config.get("brain.local_url")).rstrip("/") + "/chat/completions"
    body = {"model": now[0], "messages": [{"role": "user", "content": SPEED_PROMPT}], "temperature": 0,
            "max_tokens": 120, "reasoning_effort": "none", "stream": False}
    timings = []
    for _ in range(2):  # the first request may still be warming the model up
        start = time.monotonic()
        try:
            reply = _post(url, body, SPEED_S)
        except OSError as error:
            raise RuntimeError(f"the local server didn't answer ({error})") from error
        seconds = max(time.monotonic() - start, 1e-3)
        tokens = int((reply.get("usage") or {}).get("completion_tokens") or 0)
        timings.append((seconds, tokens))
    (first, _), (warm, tokens) = timings
    if not tokens:
        return f"The local model answered in {warm:.1f} s, but didn't say how many tokens it wrote."
    name = _named(now[0], downloaded()).split(" (")[0]
    return f"{name} writes about {tokens / warm:.0f} tokens a second (first answer {first:.1f} s, then {warm:.1f} s)."


# ---------- registration ----------

register(Spec(kind="localmodel.status", title="Which local model is loaded", risk="read", run=_status,
              describe=lambda a: "say which local model is loaded"))
register(Spec(kind="localmodel.load", title="Load a local model (LM Studio)", risk="change", run=_load,
              verify=_check_load, describe=lambda a: f"load the local model {a.get('name', '')}",
              args={"name": "the model's name, e.g. qwen or gemma"},
              example={"name": "no model has this jarvis usertest name"}))  # stops at "I have no local model called"
register(Spec(kind="localmodel.unload", title="Unload the local model", risk="change", run=_unload,
              describe=lambda a: f"unload the local model {a.get('name', '')}".strip(),
              args={"name": "optional: only this model"},
              example={"name": "no model has this jarvis usertest name"}))  # stops at "I have no local model called"
register(Spec(kind="localmodel.speed", title="How fast is the local model", risk="read", run=_speed,
              describe=lambda a: "measure how fast the local model is"))
