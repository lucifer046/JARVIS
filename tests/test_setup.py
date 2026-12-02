"""setup.py's browser control step (F275, D221): the open-browser-use download, its checksum, Chrome's link file, and
what a fresh clone's first `python run.py` does. Nothing is downloaded and no real Chrome file is touched."""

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
    setup.ensure_venv()
    assert ran == expected


def test_setup_includes_the_browser(monkeypatch):
    ran = []
    for name in ("install_libraries", "install_browser", "build_web_ui"):
        monkeypatch.setattr(setup, name, lambda name=name: ran.append(name))
    monkeypatch.setattr(setup, "run", lambda argv: None)
    setup.setup(models=False)
    assert "install_browser" in ran
