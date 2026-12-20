"""The privacy check (D247): personal details from your own data folder never reach the repository. Made-up data
only, in the test's own JARVIS_HOME, HOME and git repository; the real ~/.jarvis and Chrome are never read."""

import json
import subprocess

import pytest

import privacy_check
from jarvis.core import config, paths

ENV_GIT = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]


@pytest.fixture
def mine(tmp_path, monkeypatch):
    """A made-up owner: a community with fancy-font groups, people, keys, Chrome profiles and a private list."""
    monkeypatch.setenv("HOME", str(tmp_path / "home" / "rekha"))
    monkeypatch.setattr(privacy_check, "_addresses", lambda: ["192.168.1.77"])
    folder = paths.home() / "config"
    (folder / "whatsapp.toml").write_text(
        'community = "𝑵𝒐𝒓𝒕𝒉𝒘𝒊𝒏𝒅 𝑪𝒐𝒖𝒏𝒄𝒊𝒍 | 𝟐𝟎𝟐𝟔–𝟐𝟕"\nalways_ask_people = ["Rohan Iyer"]\n'
        '[[groups]]\nname = "𝑻𝒆𝒄𝒉 𝑾𝒊𝒏𝒈 • 𝟐𝟎𝟐𝟔–𝟐𝟕"\nmode = "read"\n', encoding="utf-8")
    config.set_value("user.name", "Rekha Verma")
    # D325: the important people as config.upgrade writes them into the guide; "Ma" is too short to count (MIN_LEN)
    config.set_value("proactive.guide", "Messages from these people matter to me: Nani, Ma.\nNo breaks before 6 PM.")
    config.set_value("worktime.study_words", ["lecture", "WEB III"])
    (folder / "secrets.env").write_text("GROQ_API_KEY=gsk_madeup_1234567890\n")
    (folder / "private-words.txt").write_text("# mine\nrekha.v@example.org\nIIKT\n!Northwind Council\n")
    chrome = tmp_path / "config" / "google-chrome"  # XDG_CONFIG_HOME (conftest)
    chrome.mkdir(parents=True, exist_ok=True)
    (chrome / "Local State").write_text(json.dumps({"profile": {"info_cache": {
        "Default": {"name": "Personal"}, "Profile 3": {"name": "Meenal"}}}}))
    return privacy_check.private_words()


def test_what_is_yours_is_read_from_your_own_data_folder(mine, tmp_path):
    assert mine["tech wing"] == "a WhatsApp community or group name"  # fancy font, the year ending dropped
    assert "rohan iyer" in mine and mine["rekha verma"] == "your name" and mine["meenal"] == "a Chrome profile name"
    assert "personal" not in mine and "lecture" not in mine and "ma" not in mine  # generic, a default, too short
    assert mine["nani"] == "one of your important people"
    assert mine["web iii"] == "a study word you added"
    assert mine["gsk_madeup_1234567890"] == "an API key" and "192.168.1.77" in mine
    assert str(tmp_path / "home" / "rekha").casefold() in mine and "rekha.v@example.org" in mine
    assert "northwind council" not in mine  # "!word" in private-words.txt: never flagged


def test_only_the_exact_public_text_lets_a_private_word_through(mine, monkeypatch):
    """D287: a link the owner chose to publish passes even with their name in it; the name alone is still caught,
    on the same line and in a near copy of the link."""
    monkeypatch.setattr(privacy_check, "PUBLIC_TEXT", ("https://example.org/in/meenal-sharma-12/",))
    pattern = privacy_check.matcher(mine)
    ok = '<a href="https://example.org/in/meenal-sharma-12/">Connect</a>'
    assert privacy_check.findings(ok, "App.vue", mine, pattern) == []
    found = privacy_check.findings(ok + " written by Meenal", "App.vue", mine, pattern)
    assert found == ["App.vue:1: a Chrome profile name (me…)"]  # the name outside the link is still caught
    assert privacy_check.findings("https://example.org/in/meenal-sharma-99/", "x.md", mine, pattern) != []


def test_a_finding_says_where_and_what_but_never_the_word(mine):
    pattern = privacy_check.matcher(mine)
    found = privacy_check.findings("ok line\nsent to the 𝑻𝒆𝒄𝒉 𝑾𝒊𝒏𝒈 group, cc REKHA VERMA\n", "a.md", mine, pattern)
    assert found == ["a.md:2: a WhatsApp community or group name (te…)", "a.md:2: your name (re…)"]
    assert not any("tech wing" in f or "verma" in f for f in found)
    # whole words only: a longer word that only contains one is not yours
    assert privacy_check.findings("Tech Wingspan and IIKTS", "b.md", mine, pattern) == []


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A throwaway git repository as the project."""
    root = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    monkeypatch.setattr(privacy_check, "ROOT", root)
    return root


def commit(root, name, text, message="change"):
    (root / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "-f", name], check=True)
    subprocess.run(["git", "-C", str(root), *ENV_GIT, "commit", "-q", "-m", message], check=True)


def test_a_staged_file_with_your_details_or_a_private_file_is_refused(mine, repo, capsys):
    (repo / "notes.md").write_text("The design group is fine.\n")
    subprocess.run(["git", "-C", str(repo), "add", "notes.md"], check=True)
    assert privacy_check.main([]) == 0
    (repo / "notes.md").write_text("Asked the Tech Wing about it.\n")
    (repo / "BUGS.private.md").write_text("anything\n")
    subprocess.run(["git", "-C", str(repo), "add", "-f", "notes.md", "BUGS.private.md"], check=True)
    assert privacy_check.main([]) == 1
    said = capsys.readouterr().err
    assert "notes.md:1: a WhatsApp community or group name" in said and "BUGS.private.md: a private file" in said
    assert "Tech Wing" not in said



def test_a_staged_video_or_font_is_skipped_not_a_crash(mine, repo, capsys):
    """F357: a staged binary file (a video, a font) is not text: it is skipped, as --all skips it, while the text
    files beside it are still checked. The hook used to crash on the first byte that wasn't UTF-8 (12-08)."""
    (repo / "demo.mp4").write_bytes(b"\x00\x00\x00\x20ftypisom\xe4\xff\xfe" * 50)
    (repo / "notes.md").write_text("Asked the Tech Wing about it.\n")
    subprocess.run(["git", "-C", str(repo), "add", "-f", "demo.mp4", "notes.md"], check=True)
    assert privacy_check.main([]) == 1
    said = capsys.readouterr().err
    assert "notes.md:1: a WhatsApp community or group name" in said and "demo.mp4" not in said

def test_the_history_and_a_push_are_checked_commit_by_commit(mine, repo):
    commit(repo, "a.md", "clean\n")
    commit(repo, "b.md", "ask rekha.v@example.org\n", message="mail Meenal")
    pattern = privacy_check.matcher(mine)
    found = privacy_check.check_history(mine, pattern, ["--all"])
    assert len(found) == 2 and all(f.startswith("commit ") and ":1:" not in f for f in found)
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    assert privacy_check.pushed_revisions(f"refs/heads/main {head} refs/heads/main {'0' * 40}\n") == [head]
    assert privacy_check.pushed_revisions(f"refs/heads/main {'0' * 40} refs/heads/main {head}\n") == []
    # after a history rewrite the remote's commit isn't here: the whole pushed history is checked, not nothing
    gone = "1234567890abcdef1234567890abcdef12345678"
    assert privacy_check.pushed_revisions(f"refs/heads/main {head} refs/heads/main {gone}\n") == [head]
    first = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD~1"], capture_output=True,
                           text=True).stdout.strip()
    assert privacy_check.pushed_revisions(f"refs/heads/main {head} refs/heads/main {first}\n") == [f"{first}..{head}"]


def test_install_writes_the_three_hooks(repo):
    assert "pre-commit, commit-msg, pre-push" in privacy_check.install()
    for name in ("pre-commit", "commit-msg", "pre-push"):
        hook = repo / ".git" / "hooks" / name
        assert hook.stat().st_mode & 0o111 and "privacy_check.py" in hook.read_text()


def test_the_default_study_words_are_known_without_the_settings_module(monkeypatch):
    """12-06: a git hook ran a Python without tomlkit, the defaults couldn't be loaded, and every generic study word
    ("lecture", "exam") was flagged as the owner's. They are read from config.py's source then."""
    import builtins

    real_import = builtins.__import__

    def no_config(name, *args, **kwargs):
        if name == "jarvis.core.config":
            raise ImportError("no tomlkit")
        return real_import(name, *args, **kwargs)

    loaded = privacy_check.default_study_words()
    monkeypatch.setattr(builtins, "__import__", no_config)
    assert privacy_check.default_study_words() == loaded and "lecture" in loaded and "exam" in loaded


def test_the_email_of_who_made_a_commit_is_checked_too(mine, repo):
    """12-06: merging a pull request on GitHub's website signed the merge with the owner's personal e-mail; the
    history check read only messages and changes. Author and committer e-mails are checked now; names are not (the
    owner's GitHub name is public by their choice)."""
    (repo / "c.md").write_text("clean\n")
    subprocess.run(["git", "-C", str(repo), "add", "c.md"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=Meenal", "-c", "user.email=rekha.v@example.org",
                    "-c", "commit.gpgsign=false", "commit", "-q", "-m", "clean message"], check=True)
    found = privacy_check.check_history(mine, privacy_check.matcher(mine), ["--all"])
    assert len(found) == 1 and "private-words" in found[0]  # the e-mail; the name "Meenal" is not flagged


def test_a_persons_name_is_private_in_the_old_and_the_new_whatsapp_list(mine):
    """D314: the old always_ask_people list and the new people[{name, rule}] are both read, so an owner who has not
    saved since the update is still protected."""
    file = paths.home() / "config" / "whatsapp.toml"
    new = 'people = [{name = "Kavita Menon", rule = "skip"}, {name = "Sunil Das", rule = "draft"}]\n'
    file.write_text(new + file.read_text(encoding="utf-8"), encoding="utf-8")  # top-level keys go before [[groups]]
    found = privacy_check.private_words()
    assert "rohan iyer" in found and "kavita menon" in found and "sunil das" in found
