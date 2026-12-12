"""macOS (platforms P3, v1.45, D303): the Mac's own places, tools and keys, tested on any machine.

Most tests make the system say "macos" (core/platform.py system()) and check what each door does there, with fakes
for every program. The tests at the end run only on a real Mac (GitHub's macos-latest runner) and read the real
system. The Arch guard tests check that Linux answers exactly as before P3. Every name and path here is made up.
"""

import io
import json
import os
import sys
import tarfile
from pathlib import Path

import pytest

import setup
from jarvis.browser import obu, profiles
from jarvis.core import config, paths, platform
from jarvis.hands import keymouse, tools
from jarvis.tts import engine

ON_A_MAC = sys.platform == "darwin"


@pytest.fixture
def mac(monkeypatch, tmp_path):
    """This machine says it is a Mac, with a home folder of the test's own (never the runner's real one)."""
    monkeypatch.setattr(platform, "system", lambda: "macos")
    monkeypatch.setenv("HOME", str(tmp_path / "mac-home"))
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    return tmp_path / "mac-home"


# ---------- places ----------

def test_a_mac_keeps_its_sockets_in_its_own_temporary_folder(mac, monkeypatch, tmp_path):
    monkeypatch.setattr(paths.tempfile, "gettempdir", lambda: str(tmp_path / "T"))
    assert paths.runtime_dir() == tmp_path / "T" / "jarvis"
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))  # set by hand (or a test): it still wins
    assert paths.runtime_dir() == tmp_path / "run" / "jarvis"


def test_chrome_lives_under_application_support_on_a_mac(mac):
    chrome = mac / "Library" / "Application Support" / "Google" / "Chrome"
    assert paths.browser_dir() == chrome
    assert paths.browser_dir("brave") == mac / "Library" / "Application Support" / "BraveSoftware" / "Brave-Browser"
    assert paths.hosts_dir() == chrome / "NativeMessagingHosts"
    assert obu.host_link() == chrome / "NativeMessagingHosts" / f"{obu.HOST}.json"


def test_chrome_profiles_are_found_in_the_mac_folder(mac):
    root = paths.browser_dir("chrome")
    root.mkdir(parents=True)
    (root / "Local State").write_text(json.dumps({"profile": {"info_cache": {"Default": {"name": "Rekha"}}}}))
    found = profiles.every()
    assert [(p.browser, p.directory, p.name) for p in found] == [("chrome", "Default", "Rekha")]


def test_linux_folders_are_as_before(monkeypatch, tmp_path):
    """Arch guard: on Linux the folders are exactly the ones used before P3."""
    monkeypatch.setattr(platform, "system", lambda: "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    assert paths.browser_dir() == tmp_path / "config" / "google-chrome"
    assert paths.hosts_dir("chromium") == tmp_path / "config" / "chromium" / "NativeMessagingHosts"
    assert paths.runtime_dir() == tmp_path / "run" / "jarvis"
    monkeypatch.delenv("XDG_CONFIG_HOME")
    assert paths.browser_dir() == Path.home() / ".config" / "google-chrome"


# ---------- tools, keys and secrets ----------

def test_doctor_lists_the_mac_tools_with_homebrew_hints(mac):
    assert set(platform.wanted()) == set(platform.TOOLS_ON_MAC) and "wtype" not in platform.wanted()
    assert platform.install_hint("blueutil").startswith("brew install blueutil")
    assert platform.distro() == "macos" and set(platform.tools()) == set(platform.TOOLS_ON_MAC)


def test_the_keychain_is_asked_on_a_mac(mac, monkeypatch):
    """P3: a key stored with `security add-generic-password -s jarvis -a NAME -w` is found; Linux asks secret-tool.
    (The lookup itself is replaced in every test by conftest, so the command is what is checked.)"""
    keyring = config._keyring_command
    assert keyring("GROQ_API_KEY") == ["security", "find-generic-password", "-s", "jarvis", "-a", "GROQ_API_KEY",
                                       "-w"]
    monkeypatch.setattr(platform, "system", lambda: "linux")
    assert keyring("GROQ_API_KEY") == ["secret-tool", "lookup", "service", "jarvis", "key", "GROQ_API_KEY"]


def test_app_shortcuts_use_cmd_and_the_clipboard_uses_pbcopy(mac, monkeypatch):
    done = []
    monkeypatch.setattr(tools, "change", lambda args, stdin=None, **kw: done.append((args, stdin)))
    monkeypatch.setattr(tools, "read", lambda args, **kw: done.append((args, None)) or "copied words")
    assert keymouse.primary() == "cmd"
    keymouse._clipboard_set("a secret", sensitive=True)
    assert keymouse._clipboard_get() == "copied words"
    assert done == [(["pbcopy"], "a secret"), (["pbpaste"], None)]
    monkeypatch.setattr(platform, "system", lambda: "linux")
    assert keymouse.primary() == "ctrl"  # Arch guard


# ---------- the voice model's facts ----------

def test_ram_and_avx2_are_read_with_sysctl_on_a_mac(mac, monkeypatch):
    values = {"hw.memsize": str(16 * 1024 ** 3), "machdep.cpu.leaf7_features": "SMEP BMI1 AVX2 BMI2"}
    monkeypatch.setattr(engine, "_sysctl", lambda name: values.get(name, ""))
    assert engine._ram_gb() == 16.0
    monkeypatch.setattr(engine.os, "uname", lambda: os.uname_result(("Darwin", "mac", "24", "", "x86_64")))
    assert engine._has_avx2()  # an Intel Mac with AVX2
    values["machdep.cpu.leaf7_features"] = "SMEP BMI1"
    assert not engine._has_avx2()  # an older Intel Mac without it: Phonon
    monkeypatch.setattr(engine.os, "uname", lambda: os.uname_result(("Darwin", "mac", "24", "", "arm64")))
    assert engine._has_avx2()  # Apple Silicon: its own vector unit runs both models well
    values.clear()
    assert engine._ram_gb() == 0  # unreadable: never a reason on its own


# ---------- the browser bridge's Mac program ----------

def test_setup_takes_the_browser_program_for_this_mac(mac, monkeypatch, tmp_path, capsys):
    """The pinned package has darwin-arm64 and darwin-amd64 builds (checked 2026-12-11): an Apple Silicon Mac gets
    darwin-arm64, checked against the same SHA-512."""
    program = b"#!/bin/sh\necho mac program\n"
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as archive:
        for folder, body in (("linux-arm64", b"linux"), ("darwin-arm64", program)):
            info = tarfile.TarInfo(f"package/native/{folder}/open-browser-use")
            info.size = len(body)
            archive.addfile(info, io.BytesIO(body))
    body = data.getvalue()
    import base64
    import hashlib

    monkeypatch.setattr(setup.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(body))
    monkeypatch.setattr(setup, "OBU_SHA512", base64.b64encode(hashlib.sha512(body).digest()).decode())
    chrome = paths.browser_dir()
    monkeypatch.setattr(setup, "CHROME", chrome)
    monkeypatch.setattr(setup, "OBU_MANIFEST", chrome / "NativeMessagingHosts" / f"{setup.OBU_HOST}.json")
    monkeypatch.setattr(setup.webbrowser, "open", lambda url: None)
    monkeypatch.setattr(setup.platform, "machine", lambda: "arm64")
    setup.install_browser()
    assert (paths.folder("bin") / "open-browser-use").read_bytes() == program
    assert json.loads(setup.OBU_MANIFEST.read_text())["path"] == str(paths.folder("bin") / "open-browser-use")
    monkeypatch.setattr(platform, "system", lambda: "windows")
    (paths.folder("bin") / "open-browser-use").unlink()
    assert not setup.install_browser() and "no open-browser-use for windows" in capsys.readouterr().out


# ---------- on a real Mac only (GitHub's macos-latest runner) ----------

@pytest.mark.real_mac
@pytest.mark.skipif(not ON_A_MAC, reason="reads the real macOS")
def test_the_real_mac_is_known(monkeypatch):
    monkeypatch.delenv("XDG_RUNTIME_DIR")  # the Mac's own folder, not the test's long one (conftest sets it)
    assert platform.system() == "macos" and platform.distro() == "macos"
    assert platform.mac_version().split(".")[0].isdigit()
    assert engine._ram_gb() > 0
    assert len(str(paths.runtime_dir() / "jarvis.sock")) < 104  # a Mac socket path's limit
