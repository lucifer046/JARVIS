"""Keep your personal details out of the Jarvis repository (D247): a check git runs before every commit and push.

  python privacy_check.py --install    once per clone: git runs the check before each commit and push (setup.py
                                       does this for you)
  python privacy_check.py              check what is staged for the next commit (the pre-commit hook)
  python privacy_check.py --all        check every file git tracks or would add
  python privacy_check.py --history    check every commit on every branch (after a history rewrite, say)
  python privacy_check.py --message F  check a commit message in file F (the commit-msg hook)

What counts as yours is read at check time from your own data folder (~/.jarvis, or JARVIS_HOME), so the list
itself is never in the repository: your WhatsApp community, its groups and people (whatsapp.toml), your name, your
important people and your own study words (config.toml), your Chrome profiles' names, your home folder's path, this
computer's network addresses, your API keys and web UI token, and anything you add to
~/.jarvis/config/private-words.txt (one per line: your e-mail, real name, nicknames …; "!word" = never flag it).
Fancy-font names (𝑮𝒓𝒐𝒖𝒑) are matched as plain letters. The exact text in PUBLIC_TEXT below is what the owner
chose to publish (D287: the developer's links on the website); a private word inside it is not flagged, and the same
word anywhere else still is. Private files (*.private.*, secrets.env, .env) are refused
by name. A finding shows where and what kind, and only the first letters of the word, so the word itself never
lands in a log or a transcript.
Standard library only (and jarvis/core/paths.py, which is too), like update.py: it runs from a git hook.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tomllib
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))  # jarvis/core/paths.py, when run as a script or a hook
from jarvis.core import paths  # noqa: E402  (standard library only)

# Chrome profile names everyone has: never flagged (the rest of your profiles' names are personal)
GENERIC_PROFILES = {"personal", "work", "study", "study 2", "default", "guest", "home", "school", "person 1"}
MIN_LEN = 4  # shorter words would flag ordinary text
PRIVATE_FILES = re.compile(r"(^|/)([^/]*\.private\.[^/]*|secrets\.env|\.env(\.[^/]*)?)$")
GROUP_ENDING = re.compile(r"\s*[•|·-]?\s*\d{4}\s*[-–]\s*\d{2,4}\s*$")  # "• 2026–27": the year, not the name
HOOKS = {"pre-commit": "", "commit-msg": ' --message "$1"', "pre-push": " --push"}
# D287, D292: text the owner chose to make public, exactly as written, on the website's Built by panel
# (site/src/App.vue): the developer's LinkedIn address and the name line. Whole items only, never a part of one (a
# part would let near copies through): the name is listed with its HTML around it, so the same name anywhere else is
# still refused. Keep this list to what the owner asked for, and nothing else.
PUBLIC_TEXT = (
    "https://www.linkedin.com/in/divya-prakash-5b564b273/",
    '<p class="credit-name">Divya Prakash</p>',
)


# ---------- what is yours (read from ~/.jarvis at check time) ----------

def plain(text: str) -> str:
    """Text as plain, lower-case letters: fancy fonts to normal ones (NFKC), spaces squeezed."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).casefold()


def _toml(path: Path) -> dict:
    """A TOML file, or {} when it is missing or unreadable."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def private_words() -> dict[str, str]:
    """{word (plain): what kind it is} for everything personal this computer knows, minus your "!word" lines."""
    found: dict[str, str] = {}

    def add(value, kind: str) -> None:
        word = plain(str(value or "")).strip()
        if len(word) >= MIN_LEN:
            found.setdefault(word, kind)

    config = paths.home() / "config"
    # 1. WhatsApp: the community, its groups (without their "• 2026–27" ending) and people
    whatsapp = _toml(config / "whatsapp.toml")
    # "community" is the old single-community form (before D312); "communities" the new one
    names = [whatsapp.get("community", ""), *whatsapp.get("communities", [])]
    for name in names + [g.get("name", "") for g in whatsapp.get("groups", [])]:
        add(GROUP_ENDING.sub("", plain(name)), "a WhatsApp community or group name")
    # "always_ask_people" is the old list (before D314): read both, so a file not saved since is still protected
    for person in whatsapp.get("always_ask_people", []):
        add(person, "a person from your WhatsApp settings")
    for person in whatsapp.get("people", []):
        add(person.get("name") if isinstance(person, dict) else "", "a person from your WhatsApp settings")
    # 2. you: your name, your important people, the study words you added yourself
    settings = _toml(paths.config_file())
    add(settings.get("user", {}).get("name"), "your name")
    # D325: the important people became a line of the proactive mind's guide (config.upgrade writes it once); the
    # old list is read too, for a config Jarvis hasn't upgraded yet. Names you write elsewhere in the guide are free
    # text: put them in private-words.txt
    proactive = settings.get("proactive", {})
    people = list(proactive.get("important_people", []))
    if line := re.search(r"matter to me: (.+?)\.?$", str(proactive.get("guide", "")), re.M):
        people += line.group(1).split(",")
    for person in people:
        add(person, "one of your important people")
    defaults = {plain(w) for w in default_study_words()}  # generic; only the ones you added are yours
    for word in settings.get("worktime", {}).get("study_words", []):
        if plain(word) not in defaults:
            add(word, "a study word you added")
    # 3. your Chrome profiles' names (the generic ones excepted)
    for profile in _chrome_profiles():
        if plain(profile) not in GENERIC_PROFILES:
            add(profile, "a Chrome profile name")
    # 4. this computer: the home folder's path and its network addresses
    add(str(Path.home()), "your home folder's path")
    for address in _addresses():
        add(address, "a network address of this computer")
    # 5. secrets: API keys and the web UI's token, exactly
    for line in _read(config / "secrets.env").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            add(line.split("=", 1)[1].strip().strip("'\""), "an API key")
    add(_read(config / "ui-token").strip(), "the web UI's login token")
    # 6. your own list; "!word" lines are never flagged
    allowed = set()
    for line in _read(config / "private-words.txt").splitlines():
        line = line.strip()
        if line.startswith("!"):
            allowed.add(plain(line[1:]).strip())
        elif line and not line.startswith("#"):
            add(line, "a word from your private-words.txt")
    return {word: kind for word, kind in found.items() if word not in allowed}


def default_study_words() -> list[str]:
    """The study words every install starts with (jarvis/core/config.py's DEFAULTS). Read from the source when the
    module can't be imported: a git hook may run a Python without tomlkit, and then every generic study word
    ("lecture", "exam") was flagged as yours (12-06)."""
    try:
        from jarvis.core.config import DEFAULTS
        return list(DEFAULTS["worktime"]["study_words"])
    except Exception:  # noqa: BLE001 (tomlkit missing, or the module changed)
        found = re.search(r'"study_words":\s*\[(.*?)\]', _read(ROOT / "jarvis" / "core" / "config.py"), re.S)
        return re.findall(r'"([^"]+)"', found.group(1)) if found else []


def _read(path: Path) -> str:
    """A file's text, or "" when it can't be read."""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _chrome_profiles() -> list[str]:
    """The names of your Chrome profiles (from Chrome's Local State), [] without Chrome."""
    # XDG_CONFIG_HOME first, like jarvis/browser/profiles.py (tests point it at a folder of their own)
    state = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "google-chrome" / "Local State"
    try:
        cache = json.loads(state.read_text(encoding="utf-8"))["profile"]["info_cache"]
        return [str(v.get("name", "")) for v in cache.values()]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _addresses() -> list[str]:
    """This computer's IPv4 addresses on its networks (Wi-Fi, Tailscale …), without 127.x."""
    try:
        out = subprocess.run(["ip", "-4", "-o", "addr"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [ip for ip in re.findall(r"inet (\d+\.\d+\.\d+\.\d+)", out) if not ip.startswith("127.")]


# ---------- finding them ----------

def matcher(words: dict[str, str]):
    """One regex for all words: whole words where a word starts or ends with a letter or digit."""
    parts = []
    for word in sorted(words, key=len, reverse=True):
        part = re.escape(word)
        if word[0].isalnum():
            part = r"(?<![\w])" + part
        if word[-1].isalnum():
            part += r"(?![\w])"
        parts.append(part)
    return re.compile("|".join(parts)) if parts else None


def findings(text: str, where: str, words: dict[str, str], pattern) -> list[str]:
    """Each line of `text` that holds a private word: "where:line: kind (ab…)"."""
    if pattern is None:
        return []
    found = []
    public = [plain(t) for t in PUBLIC_TEXT]
    for number, line in enumerate(text.splitlines(), 1):
        line = plain(line)
        for allowed in public:  # the owner's approved public text is blanked out before looking (D287)
            line = line.replace(allowed, " ")
        for hit in pattern.finditer(line):
            word = hit.group(0)
            found.append(f"{where}:{number}: {words.get(word, 'a private word')} ({word[:2]}…)")
    return found


def git(*args: str, raw: bool = False) -> str | bytes:
    """One git command in the project; its output ("" on failure). As text, any byte that isn't UTF-8 is replaced
    (a log can hold a binary file's name or a stray byte); raw=True gives the bytes as they are."""
    done = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=False)
    return done.stdout if raw else done.stdout.decode("utf-8", errors="replace")


def check_staged(words, pattern) -> list[str]:
    """The files staged for the next commit: their names and their staged contents."""
    problems = []
    for name in git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split("\0"):
        if not name:
            continue
        if PRIVATE_FILES.search(name):
            problems.append(f"{name}: a private file, never committed (*.private.*, secrets.env, .env)")
            continue
        try:
            text = git("show", f":{name}", raw=True).decode("utf-8")
        except UnicodeDecodeError:
            continue  # F357: pictures, fonts, videos are not text (--all skips them the same way)
        problems += findings(text, name, words, pattern)
    return problems


def check_all(words, pattern) -> list[str]:
    """Every file git tracks or would add (ignored files are skipped)."""
    problems = []
    for name in git("ls-files", "-co", "--exclude-standard", "-z").split("\0"):
        path = ROOT / name
        if not name or not path.is_file():
            continue
        if PRIVATE_FILES.search(name):
            problems.append(f"{name}: a private file that git would add")
            continue
        try:
            problems += findings(path.read_text(encoding="utf-8"), name, words, pattern)
        except (UnicodeDecodeError, OSError):
            continue  # pictures, fonts, models
    return problems


def check_history(words, pattern, revisions: list[str]) -> list[str]:
    """Every commit in `revisions`: its author's and committer's e-mail, its message, the lines and files it
    added."""
    # the e-mail of who wrote and committed each commit too (12-06: a merge on GitHub's website was signed with the
    # owner's personal e-mail). Names are left alone: the owner's GitHub name is public by their choice
    log = git("log", *revisions, "-p", "--no-color", "--format=commit %H%n<%ae> <%ce>%n%B")
    problems, commit = [], "?"
    for line in log.splitlines():
        if line.startswith("commit ") and len(line) == 47:
            commit = line[7:15]
        elif line.startswith("+++ b/") and PRIVATE_FILES.search(line[6:]):
            problems.append(f"commit {commit}: a private file {line[6:]}")
        elif not line.startswith(("---", "+++", "-", "@@", "diff ", "index ")):
            # one line at a time, so findings' line number says nothing here: dropped
            problems += [p.replace(f"commit {commit}:1:", f"commit {commit}:", 1)
                         for p in findings(line, f"commit {commit}", words, pattern)]
    return list(dict.fromkeys(problems))  # the same finding twice in one commit (author and committer) once


def pushed_revisions(stdin: str) -> list[str]:
    """The pre-push hook's lines "<local ref> <local sha> <remote ref> <remote sha>" as rev-list ranges."""
    revisions = []
    for line in stdin.splitlines():
        parts = line.split()
        if len(parts) == 4 and set(parts[1]) != {"0"}:  # a deleted branch pushes nothing
            # a new branch, or a remote commit this clone doesn't have (a force-push after a history rewrite):
            # everything the pushed commit holds is checked, never nothing
            known = set(parts[3]) != {"0"} and not subprocess.run(
                ["git", "-C", str(ROOT), "cat-file", "-e", parts[3] + "^{commit}"], capture_output=True).returncode
            revisions.append(f"{parts[3]}..{parts[1]}" if known else parts[1])
    return revisions


# ---------- the hooks ----------

def install() -> str:
    """Write git hooks that run this check before a commit, on its message, and before a push."""
    hooks = Path(git("rev-parse", "--git-path", "hooks").strip() or ".git/hooks")
    hooks = hooks if hooks.is_absolute() else ROOT / hooks
    hooks.mkdir(parents=True, exist_ok=True)
    for name, extra in HOOKS.items():
        hook = hooks / name
        # the project's own Python when it is set up (it has every library), else the system's
        hook.write_text("#!/bin/sh\n# D247: personal details never reach the repository (privacy_check.py)\n"
                        'top="$(git rev-parse --show-toplevel)"\n'
                        'py="$top/.venv/bin/python"; [ -x "$py" ] || py=python3\n'
                        f'exec "$py" "$top/privacy_check.py"{extra}\n')
        hook.chmod(0o755)
    return f"privacy check installed in {hooks} (pre-commit, commit-msg, pre-push)"


def main(argv: list[str] | None = None) -> int:
    """The command line (see the top of this file). Exit 1 when something personal was found."""
    parser = argparse.ArgumentParser(description="Keep personal details out of the Jarvis repository")
    parser.add_argument("--install", action="store_true", help="install the git hooks")
    parser.add_argument("--all", action="store_true", help="check every file git tracks or would add")
    parser.add_argument("--history", action="store_true", help="check every commit on every branch")
    parser.add_argument("--push", action="store_true", help="(pre-push hook) check the commits being pushed")
    parser.add_argument("--message", help="(commit-msg hook) check this commit message file")
    options = parser.parse_args(argv)
    if options.install:
        print(install())
        return 0
    words = private_words()
    pattern = matcher(words)
    if options.message:
        problems = findings(_read(Path(options.message)), "the commit message", words, pattern)
    elif options.all:
        problems = check_all(words, pattern)
    elif options.history:
        problems = check_history(words, pattern, ["--all"])
    elif options.push:
        problems = check_history(words, pattern, pushed_revisions(sys.stdin.read()))
    else:
        problems = check_staged(words, pattern)
    if not problems:
        return 0
    print("privacy check: personal details found (D247). Replace them with made-up ones, or put the full\n"
          "version in a *.private.* file (never committed):", file=sys.stderr)
    for problem in problems[:50]:
        print("  " + problem, file=sys.stderr)
    if len(problems) > 50:
        print(f"  … and {len(problems) - 50} more", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
