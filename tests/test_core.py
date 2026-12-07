"""Tests for jarvis/core: paths, config, log, and the CLI that uses them."""

import stat
from pathlib import Path

import pytest

from jarvis import cli
from jarvis.core import config, log, paths

PROJECT = Path(__file__).resolve().parent.parent


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_home_follows_jarvis_home(temp_jarvis_home):
    assert paths.home() == temp_jarvis_home.resolve()
    assert paths.folder("data") == temp_jarvis_home.resolve() / "data"


def test_default_home_is_hidden_folder(monkeypatch):
    monkeypatch.delenv("JARVIS_HOME")
    assert paths.home() == Path.home() / ".jarvis"


def test_ensure_creates_private_folders(temp_jarvis_home):
    import shutil

    shutil.rmtree(temp_jarvis_home)  # conftest already made it; start from nothing
    created = paths.ensure()
    assert paths.home() in created
    for name in paths.FOLDERS:
        assert paths.folder(name).is_dir()
        assert mode(paths.folder(name)) == 0o700
    assert paths.ensure() == []  # second run creates nothing


def test_atomic_write_is_private(temp_jarvis_home):
    file = paths.home() / "x" / "a.txt"
    paths.write_text_atomic(file, "hello")
    assert file.read_text() == "hello"
    assert mode(file) == 0o600
    assert list(file.parent.iterdir()) == [file]  # no temp file left behind


def test_config_defaults_and_blank_means_unset(temp_jarvis_home):
    assert config.get("safety.level") == "task"
    paths.ensure()
    paths.config_file().write_text('[voice]\nname = ""\nspeed = 1.2\n')
    assert config.get("voice.name") == "M1"
    assert config.get("voice.speed") == 1.2


def test_set_value_keeps_comments(temp_jarvis_home):
    paths.ensure()
    config.write_default_file()
    config.set_value("voice.name", "F2")
    text = paths.config_file().read_text()
    assert "comments are kept" in text
    assert config.get("voice.name") == "F2"


def test_secret_from_file(temp_jarvis_home, monkeypatch):
    monkeypatch.delenv("JARVIS_TEST_KEY", raising=False)
    monkeypatch.setattr(config, "_from_keyring", lambda name: None)
    paths.ensure()
    paths.write_text_atomic(paths.secrets_file(), "# keys\nJARVIS_TEST_KEY='abc123'\n")
    assert config.secret("JARVIS_TEST_KEY") == "abc123"
    assert config.secrets_file_is_private()


def test_a_key_with_a_line_break_inside_is_refused(temp_jarvis_home, monkeypatch):
    """F342: a pasted value with a line break inside would have written a second key into secrets.env."""
    monkeypatch.setattr(config, "_from_keyring", lambda name: None)
    paths.ensure()
    config.set_secret("GROQ_API_KEY", "  gsk_abc123  ")  # spaces round it are trimmed
    for bad in ("gsk_abc\nANTHROPIC_API_KEY=other", "gsk abc", "x" * (config.SECRET_MAX + 1)):
        with pytest.raises(ValueError, match="doesn't look like a key"):
            config.set_secret("GROQ_API_KEY", bad)
    assert paths.secrets_file().read_text() == "GROQ_API_KEY=gsk_abc123\n"  # the good key is still the only line


def test_log_hides_secrets(temp_jarvis_home):
    paths.ensure()
    log.setup(to_console=False)
    log.get("test").info("using api_key=sk-abcdefghijklmnop1234 now")
    text = paths.log_file().read_text()
    assert "abcdefghijklmnop" not in text
    assert "[jarvis.test]" in text
    assert mode(paths.log_file()) == 0o600


def test_cli_creates_home_and_nothing_in_project(temp_jarvis_home, capsys):
    before = set(PROJECT.iterdir())
    assert cli.main(["paths"]) == 0
    assert str(paths.home()) in capsys.readouterr().out
    assert paths.config_file().exists()
    assert set(PROJECT.iterdir()) == before


def test_doctor_runs(temp_jarvis_home):
    cli.start()
    checks = cli.doctor_checks()
    assert any(what == "config.toml parses" and status == cli.OK for status, what, _ in checks)


def test_ctl_set_takes_both_styles():
    """F217 (11-26 23:49): "ctl set key=worktime.study_words value=[…]" was refused as an unknown setting."""
    assert cli.ctl_args("set", ["voice.speed", "1.2"]) == {"key": "voice.speed", "value": 1.2}
    # D236: the reader key runs "ctl reader toggle" (close it when open); plain "ctl reader" only opens
    assert cli.ctl_args("reader", ["toggle"]) == {"toggle": True} and cli.ctl_args("reader", []) == {}
    assert cli.ctl_args("set", ["key=worktime.study_words", 'value=["lecture"]']) == \
        {"key": "worktime.study_words", "value": ["lecture"]}
