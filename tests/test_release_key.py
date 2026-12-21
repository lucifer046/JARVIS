"""F513, F516 (v1.48): the phone app's release builds. A build checks that the APK is signed with the release key, so
phones on the last release can update; Gradle's Java memory is capped. Nothing is built: the check is given
made-up certificate digests."""

import importlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "b" * 64  # made-up certificate digests
OTHER = "9" * 64


def phone_app():
    """usertests/phone_app.py as a module (its bootstrap only checks the virtual environment)."""
    return importlib.import_module("usertests.phone_app")


def test_a_build_signed_with_the_release_key_passes_and_another_key_stops_it(tmp_path):
    """F516 (12-21): 0.1.47 was signed by a new PC's own key and Android refused to update 0.1.45 with it."""
    app = phone_app()
    recorded = tmp_path / "release-cert.sha256"
    assert "no release key is recorded" in app.key_check(RELEASE, recorded, new_key=False)
    assert app.key_check(RELEASE, recorded, new_key=True) == ""  # a deliberate key change records the new one
    assert recorded.read_text().strip() == RELEASE
    assert app.key_check(RELEASE, recorded, new_key=False) == ""  # a match
    problem = app.key_check(OTHER, recorded, new_key=False)  # a mismatch
    assert "signed with another key" in problem and "key.properties" in problem and "--new-key" in problem
    assert "couldn't be read" in app.key_check("", recorded, new_key=False)


def test_the_certificate_is_read_from_apksigner(tmp_path, monkeypatch):
    """apksigner's "Signer #1 certificate SHA-256 digest" line; '' without build-tools."""
    app = phone_app()
    tools = tmp_path / "build-tools" / "36.0.0"
    tools.mkdir(parents=True)
    (tools / "apksigner").write_text("")

    def fake(args, **_kwargs):
        """Stand-in for apksigner."""
        return subprocess.CompletedProcess(args, 0, f"Signer #1 certificate DN: CN=Android Debug\n"
                                                    f"Signer #1 certificate SHA-256 digest: {RELEASE}\n", "")
    monkeypatch.setattr(app.subprocess, "run", fake)
    assert app.apk_cert(tmp_path / "app.apk", {"ANDROID_HOME": str(tmp_path)}) == RELEASE
    assert app.apk_cert(tmp_path / "app.apk", {"ANDROID_HOME": str(tmp_path / "none")}) == ""


def test_release_builds_cap_java_and_sign_with_one_release_key():
    """F513: Gradle's Java is capped (it was up to 8 GB) and the Kotlin compiler runs inside it; F516: release builds
    use the release key named in the git-ignored key.properties, else this PC's debug key."""
    properties = (ROOT / "mobile" / "android" / "gradle.properties").read_text()
    assert "-Xmx3G" in properties and "-Xmx8G" not in properties
    assert "kotlin.compiler.execution.strategy=in-process" in properties
    gradle = (ROOT / "mobile" / "android" / "app" / "build.gradle.kts").read_text()
    assert 'rootProject.file("key.properties")' in gradle
    assert 'signingConfigs.findByName("release") ?: signingConfigs.getByName("debug")' in gradle
    ignored = (ROOT / "mobile" / "android" / ".gitignore").read_text()
    assert "key.properties" in ignored and "**/*.jks" in ignored and "**/*.keystore" in ignored
    script = (ROOT / "usertests" / "phone_app.py").read_text()
    assert '"--stop"' in script  # Gradle stopped when a build ends
