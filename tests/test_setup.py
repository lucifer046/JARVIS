"""setup.py's browser control step (F275, D221): the open-browser-use download, its checksum, Chrome's link file, and
what a fresh clone's first `python run.py` does; the voice model chosen for the computer (D237). Nothing is downloaded,
nothing is installed and no real Chrome file is touched."""

import base64
import hashlib
import io
import json
import os
import tarfile
import urllib.error

import pytest

import setup
from jarvis.browser import profiles
from jarvis.core import config, paths

PROGRAM = b"#!/bin/sh\necho fake open-browser-use\n"


def package() -> bytes:
    """A small npm package like the real one: the program for both kinds of Linux processor."""
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as archive:
        for arch in ("amd64", "arm64"):
            info = tarfile.TarInfo(f"package/native/linux-{arch}/open-browser-use")
            info.size = len(PROGRAM)
            archive.addfile(info, io.BytesIO(PROGRAM))
    return data.getvalue()


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A machine with a fake npm registry, its own Chrome folder, and the store pages opened kept in a list."""
    body = package()
    chrome = tmp_path / "google-chrome"
    opened, downloads = [], []

    def urlopen(url, timeout):
        """The registry: always the same package."""
        downloads.append(url)
        return io.BytesIO(body)

    monkeypatch.setattr(setup.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(setup, "OBU_SHA512", base64.b64encode(hashlib.sha512(body).digest()).decode())
    monkeypatch.setattr(setup, "CHROME", chrome)
    monkeypatch.setattr(setup, "OBU_MANIFEST", chrome / "NativeMessagingHosts" / f"{setup.OBU_HOST}.json")
    monkeypatch.setattr(setup.webbrowser, "open", opened.append)
    monkeypatch.setattr(setup.platform, "machine", lambda: "x86_64")
    return type("Machine", (), {"chrome": chrome, "opened": opened, "downloads": downloads})


def test_setup_installs_the_browser_program_and_links_chrome_to_it(machine):
    """The program lands in Jarvis's own folder (never Auren's), runnable, and Chrome may start it for the extension."""
    assert setup.install_browser()
    program = paths.folder("bin") / "open-browser-use"
    assert program.read_bytes() == PROGRAM and os.access(program, os.X_OK)
    link = json.loads(setup.OBU_MANIFEST.read_text())
    assert link["path"] == str(program) and link["name"] == "com.ifuryst.open_browser_use.extension"
    assert link["allowed_origins"] == [f"chrome-extension://{profiles.OBU_ID}/"]


def test_a_second_setup_downloads_nothing(machine):
    setup.install_browser()
    setup.install_browser()
    assert len(machine.downloads) == 1
    assert not list(setup.OBU_MANIFEST.parent.glob("*.bak.*"))  # nothing changed, so nothing was backed up


def test_a_link_to_a_deleted_program_is_repaired_and_the_old_one_kept(machine):
    """F275: Chrome's link still pointed into Auren's deleted folder."""
    setup.OBU_MANIFEST.parent.mkdir(parents=True)
    setup.OBU_MANIFEST.write_text('{"path": "/gone/auren/obu/open-browser-use"}')
    setup.install_browser()
    assert json.loads(setup.OBU_MANIFEST.read_text())["path"] == str(paths.folder("bin") / "open-browser-use")
    assert len(list(setup.OBU_MANIFEST.parent.glob("*.bak.*"))) == 1


def test_a_download_that_does_not_match_is_never_installed(machine, monkeypatch, capsys):
    monkeypatch.setattr(setup, "OBU_SHA512", "something else")
    assert not setup.install_browser()
    assert not (paths.folder("bin") / "open-browser-use").exists() and not setup.OBU_MANIFEST.exists()
    assert "checksum" in capsys.readouterr().out


def test_no_internet_is_said_and_setup_goes_on(machine, monkeypatch, capsys):
    def offline(url, timeout):
        """No network."""
        raise urllib.error.URLError("no internet")
    monkeypatch.setattr(setup.urllib.request, "urlopen", offline)
    assert not setup.install_browser()
    assert "run setup again" in capsys.readouterr().out


def test_the_store_page_opens_only_when_no_profile_has_the_extension(machine):
    """Chrome lets only you add an extension: setup opens its page, once, when the program is first installed."""
    setup.install_browser()
    assert machine.opened == [setup.OBU_STORE]
    setup.install_browser()
    assert machine.opened == [setup.OBU_STORE]  # not at every setup


def test_the_store_page_stays_closed_when_a_profile_has_the_extension(machine):
    (machine.chrome / "Profile 1" / "Extensions" / profiles.OBU_ID).mkdir(parents=True)
    setup.install_browser()
    assert machine.opened == []


def test_jarvis_finds_the_program_setup_installed(machine, monkeypatch):
    from jarvis.browser import obu

    setup.install_browser()
    config.set_value("browser.obu_path", "/gone/auren/obu/open-browser-use")  # an old saved path
    assert obu.binary() == str(paths.folder("bin") / "open-browser-use")


@pytest.mark.parametrize(("venv_exists", "expected"), [(False, ["setup"]), (True, ["libraries"])])
def test_run_on_a_fresh_clone_does_the_whole_setup(monkeypatch, tmp_path, venv_exists, expected):
    """`python run.py` right after cloning sets everything up; later, changed libraries are only re-installed."""
    ran = []
    python = tmp_path / "python"
    if venv_exists:
        python.touch()
    monkeypatch.setattr(setup, "VENV_PYTHON", python)
    monkeypatch.setattr(setup, "is_ready", lambda: False)
    monkeypatch.setattr(setup, "setup", lambda: ran.append("setup"))
    monkeypatch.setattr(setup, "install_libraries", lambda: ran.append("libraries"))
    monkeypatch.setattr(setup.os, "execv", lambda *args: None)
    monkeypatch.delenv("PYTEST_CURRENT_TEST")  # as outside a test run
    setup.ensure_venv()
    assert ran == expected


def test_a_usertest_imported_by_a_test_never_runs_setup(monkeypatch, tmp_path):
    """F362 (12-08): a test imported usertests/gesture.py, whose first line is setup.ensure_venv(), while .venv was
    being rebuilt. The whole setup ran with the test's temporary JARVIS_HOME and pointed the real Chrome at a
    program in /tmp; after the next restart no browser task could work. Inside a test run nothing is installed."""
    ran = []
    monkeypatch.setattr(setup, "VENV_PYTHON", tmp_path / "python")  # no .venv, as during the rebuild
    monkeypatch.setattr(setup, "is_ready", lambda: False)
    monkeypatch.setattr(setup, "setup", lambda: ran.append("setup"))
    monkeypatch.setattr(setup, "install_libraries", lambda: ran.append("libraries"))
    monkeypatch.setattr(setup.os, "execv", lambda *args: ran.append("restart"))
    setup.ensure_venv()
    assert ran == []


def test_the_real_chrome_is_never_linked_to_a_program_in_a_temporary_folder(machine, monkeypatch, tmp_path, capsys):
    """F362: /tmp is emptied at every start, so such a link breaks browser control after the next restart. The link
    Chrome had is kept as it was, and nothing is downloaded."""
    monkeypatch.setattr(setup.tempfile, "gettempdir", lambda: str(tmp_path / "temp"))
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path / "temp" / "jarvis-home"))  # a test's (or any) temporary home
    setup.OBU_MANIFEST.parent.mkdir(parents=True)
    setup.OBU_MANIFEST.write_text('{"path": "/home/someone/.jarvis/bin/open-browser-use"}')  # outside that folder
    assert not setup.install_browser()
    assert setup.OBU_MANIFEST.read_text() == '{"path": "/home/someone/.jarvis/bin/open-browser-use"}'
    assert machine.downloads == [] and "temporary folder" in capsys.readouterr().out


def test_setup_includes_the_browser(monkeypatch):
    ran = []
    for name in ("install_browser", "build_web_ui"):
        monkeypatch.setattr(setup, name, lambda name=name: ran.append(name))
    monkeypatch.setattr(setup, "install_libraries", lambda voice: ran.append("install_libraries"))
    monkeypatch.setattr(setup, "save_voice_engine", lambda name: None)
    monkeypatch.setattr(setup, "run", lambda argv: None)
    setup.setup(models=False)
    assert "install_browser" in ran


# ---------- the voice model for this computer (D237) ----------

WEAK = {"threads": 4, "ram_gb": 3.7, "avx2": False, "loop_ms": 55.0}  # a cheap dual-core laptop


@pytest.fixture
def voice_setup(monkeypatch):
    """setup() with every slow or machine-changing step replaced: records what it installs and saves."""
    done = {"saved": [], "installed": []}
    for name in ("install_browser", "build_web_ui"):
        monkeypatch.setattr(setup, name, lambda: None)
    monkeypatch.setattr(setup, "run", lambda argv: None)
    monkeypatch.setattr(setup.subprocess, "run", lambda *args, **kwargs: None)  # doctor
    monkeypatch.setattr(setup, "install_libraries", lambda voice: done["installed"].append(voice))
    monkeypatch.setattr(setup, "save_voice_engine", lambda name: done["saved"].append(name))
    return done


def test_a_weak_computer_gets_phonon_and_the_choice_is_saved(voice_setup, monkeypatch, capsys):
    from jarvis.tts import engine

    monkeypatch.setattr(engine, "machine", lambda: dict(WEAK))
    setup.setup(models=False)
    assert voice_setup == {"installed": ["phonon"], "saved": ["phonon"]}
    assert "Phonon 31M" in capsys.readouterr().out  # the person setting up is told which voice and why


def test_a_saved_choice_is_kept_and_never_re_checked(voice_setup, monkeypatch):
    """An update must never switch the voice by itself (a busy CPU during setup could look weak)."""
    from jarvis.tts import engine

    config.set_value("voice.engine", "supertonic")
    monkeypatch.setattr(engine, "machine", lambda: pytest.fail("the computer was checked again"))
    setup.setup(models=False)
    assert voice_setup["installed"] == ["supertonic"]


@pytest.mark.parametrize(("asked", "expected"), [("phonon", "phonon"), ("supertonic", "supertonic"),
                                                 ("auto", "phonon")])
def test_voice_flag_chooses_or_checks_again(voice_setup, monkeypatch, asked, expected):
    from jarvis.tts import engine

    config.set_value("voice.engine", "supertonic")
    monkeypatch.setattr(engine, "machine", lambda: dict(WEAK))  # auto: checked again, so the weak PC gets Phonon
    setup.setup(models=False, voice=asked)
    assert voice_setup["installed"] == [expected] and voice_setup["saved"] == [expected]


def test_only_the_chosen_voice_library_is_installed(monkeypatch, tmp_path):
    """uv gets --extra phonon (and gesture, if chosen), never both voices: an exact sync removes the other one."""
    commands = []
    monkeypatch.setattr(setup, "run", lambda argv: commands.append([str(a) for a in argv]))
    monkeypatch.setattr(setup.shutil, "which", lambda name: "/usr/bin/uv" if name == "uv" else None)
    monkeypatch.setattr(setup, "STAMP", tmp_path / "stamp")
    monkeypatch.setattr(setup, "GESTURE_MARK", tmp_path / "gesture")
    setup.install_libraries("phonon")
    extras = [commands[0][i + 1] for i, arg in enumerate(commands[0]) if arg == "--extra"]
    assert extras == ["phonon"]
