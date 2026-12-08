"""Jarvis's own updates (v1.29, D238): update.py against real throw-away git repositories (a "GitHub" bare repo and
an install cloned from it), the daemon's offer, the actions and the spoken words. Setup and the service restart
are faked; nothing reaches the network or the real project folder. D280: GitHub's "latest release" is faked too
(LATEST): a push alone is never an update, a published release is."""

import asyncio
import os
import subprocess
import time

import pytest

import update
from jarvis.actions import update as update_actions
from jarvis.core import config
from jarvis.services import updates

LATEST = {"tag": ""}  # the latest published release on the fake GitHub ('' = none yet)
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@t"}


def sh(where, *args) -> str:
    """git in a folder, as the test user."""
    return subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True, check=True,
                          env=ENV).stdout.strip()


def commit(where, version: str, title: str) -> None:
    """A commit that sets jarvis/__init__.py's version."""
    (where / "jarvis").mkdir(exist_ok=True)
    (where / "jarvis" / "__init__.py").write_text(f'__version__ = "{version}"\n')
    sh(where, "add", "-A")
    sh(where, "commit", "-q", "-m", title)


@pytest.fixture
def repos(tmp_path, monkeypatch):
    """(github, author, install): a bare "GitHub", the owner's clone that pushes, and an install on main."""
    github, author, install = tmp_path / "github.git", tmp_path / "author", tmp_path / "install"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(github)], check=True)
    subprocess.run(["git", "clone", "-q", str(github), str(author)], check=True, env=ENV, capture_output=True)
    sh(author, "checkout", "-q", "-b", "main")
    commit(author, "0.1.29", "v1.29 ship it")
    sh(author, "push", "-q", "origin", "main")
    subprocess.run(["git", "clone", "-q", "-b", "main", str(github), str(install)], check=True, env=ENV)
    monkeypatch.setattr(update, "ROOT", install)
    monkeypatch.setattr(update, "set_up", lambda say: None)
    monkeypatch.setattr(update, "restart", lambda say: True)
    monkeypatch.setattr(update, "BAR_PLUGIN", tmp_path / "no-bar")  # never the real Omarchy bar
    # D280: GitHub's latest release, and the project's address (the fake GitHub is a folder, not github.com)
    sh(author, "tag", "v0.1.29")
    sh(author, "push", "-q", "origin", "v0.1.29")
    LATEST["tag"] = "v0.1.29"
    monkeypatch.setattr(update, "latest_release", lambda: LATEST["tag"])
    monkeypatch.setattr(update, "project_url", lambda: "https://github.com/example/jarvis")
    return github, author, install


def push(author, version="0.1.30", title="Faster voice") -> None:
    """The owner pushes a commit to main, without a release."""
    commit(author, version, title)
    sh(author, "push", "-q", "origin", "main")


def release(author, version="0.1.30", title="Faster voice") -> None:
    """The owner ships an update: a commit pushed to main, tagged and published as GitHub's latest release."""
    push(author, version, title)
    sh(author, "tag", f"v{version}")
    sh(author, "push", "-q", "origin", f"v{version}")
    LATEST["tag"] = f"v{version}"


def test_a_push_alone_is_never_an_update_a_release_is(repos):
    """D280: the owner pushes as often as they like; only a published release is offered, and an update stops at
    the release's commit, never at main's newer commits."""
    _, author, install = repos
    push(author, "0.1.30", "Work in progress")
    found = update.status()
    assert found["ok"] and found["behind"] == 0  # main moved, no release: nothing to install
    release(author, "0.1.31", "The release")
    released = sh(author, "rev-parse", "HEAD")
    push(author, "0.1.32", "After the release")
    found = update.status()
    assert found["ok"] and found["new_version"] == "0.1.31" and found["tag"] == "v0.1.31"
    assert found["release_url"] == "https://github.com/example/jarvis/releases/tag/v0.1.31"
    assert update.apply(lambda text: None)["result"] == "updated"
    assert sh(install, "rev-parse", "HEAD") == released  # exactly the release, not main's tip


def test_no_release_yet_is_said(repos):
    LATEST["tag"] = ""
    found = update.status()
    assert not found["ok"] and found["why"] == "there is no release on GitHub yet"


def test_the_latest_release_is_read_from_githubs_redirect(monkeypatch):
    """releases/latest redirects to the newest release's page; its tag is the answer (no API, no login)."""
    import io
    import urllib.error

    monkeypatch.setattr(update, "project_url", lambda: "https://github.com/example/jarvis")

    def opener(where, code):
        def open_(request, timeout):
            raise urllib.error.HTTPError(request.full_url, code, "", {"Location": where}, io.BytesIO())
        return type("Opener", (), {"open": staticmethod(open_)})()
    monkeypatch.setattr(update.urllib.request, "build_opener",
                        lambda *a: opener("https://github.com/example/jarvis/releases/tag/v0.1.41", 302))
    assert update.latest_release() == "v0.1.41"
    monkeypatch.setattr(update.urllib.request, "build_opener", lambda *a: opener("", 404))
    assert update.latest_release() == ""
    monkeypatch.setattr(update.urllib.request, "build_opener", lambda *a: opener("", 503))
    with pytest.raises(OSError):
        update.latest_release()


def test_up_to_date_then_an_update_is_seen(repos):
    _, author, _ = repos
    found = update.status()
    assert found["ok"] and found["behind"] == 0 and found["version"] == "0.1.29"
    release(author)
    found = update.status()
    assert found["ok"] and found["behind"] == 1 and found["new_version"] == "0.1.30"
    assert found["changes"] == ["Faster voice"] and found["count"] == 1


@pytest.mark.parametrize("how", ["branch", "changes", "commits"])
def test_a_developers_checkout_is_never_updated(repos, how):
    """The owner's own checkout (branch v1, work in progress, commits of their own) is told why, never touched."""
    _, author, install = repos
    release(author)
    if how == "branch":
        sh(install, "checkout", "-q", "-b", "v1")
    elif how == "changes":
        (install / "jarvis" / "__init__.py").write_text("# my change\n")
    else:
        commit(install, "0.1.29-dev", "my own work")
    found = update.status()
    assert not found["ok"] and found["why"]
    head = sh(install, "rev-parse", "HEAD")
    assert update.apply(lambda text: None)["why"] and sh(install, "rev-parse", "HEAD") == head


def test_an_update_is_a_fast_forward_and_is_recorded(repos):
    _, author, install = repos
    release(author)
    run = update.apply(lambda text: None)
    assert run["result"] == "updated" and run["to_version"] == "0.1.30"
    assert sh(install, "rev-parse", "HEAD") == sh(author, "rev-parse", "HEAD")
    assert update.history()["runs"][-1]["said"] is False  # the new Jarvis says it once


@pytest.mark.parametrize("failure", ["no start", "setup fails"])
def test_a_failed_update_goes_back(repos, monkeypatch, failure):
    """The new version didn't start, or setup failed: the old version comes back, and that is recorded."""
    _, author, install = repos
    before = sh(install, "rev-parse", "HEAD")
    release(author)
    if failure == "no start":
        starts = iter([False, True])  # the new one doesn't come up; the old one does
        monkeypatch.setattr(update, "restart", lambda say: next(starts))
    else:
        def broken(say):
            """Setup fails for the new version only."""
            if sh(install, "rev-parse", "HEAD") != before:
                raise subprocess.CalledProcessError(1, "setup.py")
        monkeypatch.setattr(update, "set_up", broken)
    run = update.apply(lambda text: None)
    assert run["result"] == "rolled back" and sh(install, "rev-parse", "HEAD") == before


def test_undo_goes_back_to_the_version_before(repos):
    _, author, install = repos
    before = sh(install, "rev-parse", "HEAD")
    release(author)
    update.apply(lambda text: None)
    assert update.rollback(lambda text: None)["result"] == "undone"
    assert sh(install, "rev-parse", "HEAD") == before
    assert update.rollback(lambda text: None)["result"] == ""  # nothing more to undo (that run was undone)


def test_no_git_clone_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "ROOT", tmp_path)
    assert "isn't a git clone" in update.status()["why"]


def test_the_branch_setting_is_read_without_tomlkit():
    assert update.branch_setting() == "main"
    config.set_value("updates.branch", "beta")
    assert update.branch_setting() == "beta"


# ---------- the daemon's side ----------

READY = {"ok": True, "behind": 3, "count": 2, "remote": "abc", "new_version": "0.1.30", "version": "0.1.29"}


def test_an_update_is_offered_once_then_again_a_day_later():
    now = time.time()
    assert updates.due(READY, {}, now) == ("Sir, a Jarvis update is ready: version 0.1.30, 2 changes. "
                                           "Shall I install it?")
    assert updates.due(READY, {"remote": "abc", "at": now - 3600}, now) == ""
    assert updates.due(READY, {"remote": "abc", "at": now - 25 * 3600}, now)
    assert updates.due({**READY, "remote": "newer"}, {"remote": "abc", "at": now}, now)  # a newer version
    assert updates.due({**READY, "ok": False}, {}, now) == "" and updates.due({**READY, "behind": 0}, {}, now) == ""


def test_the_offer_asks_with_the_install_action(monkeypatch):
    from tests.test_proactive import FakeConv

    conv = FakeConv()
    assert asyncio.run(updates.offer(conv, READY, time.time()))
    assert [kind for kind, _q, _o in conv.asked] == ["jarvis.update"]
    assert update_actions.history()["offered"]["remote"] == "abc"
    assert not asyncio.run(updates.offer(conv, READY, time.time()))  # asked already


def test_the_last_update_is_said_once(monkeypatch):
    from tests.test_proactive import FakeConv

    update_actions.save_history({"runs": [{"result": "updated", "to_version": "0.1.30", "said": False}]})
    said = []

    async def deliver(conv, item, away=False):
        said.append(item.text)
        return "said"

    monkeypatch.setattr(updates.delivery, "deliver", deliver)
    asyncio.run(updates.announce(FakeConv()))
    asyncio.run(updates.announce(FakeConv()))
    assert said == ["Updated to 0.1.30, sir."]
    assert "went back to 0.1.29" in updates.words({"result": "rolled back", "to_version": "0.1.30",
                                                   "from_version": "0.1.29", "why": "it didn't start"})


def test_install_refuses_with_the_reason_before_asking(monkeypatch):
    from jarvis.actions import registry

    spec = registry.get("jarvis.update")
    update_actions.STATE["status"] = {"ok": False, "why": "you're on branch v1; updates come from main"}
    with pytest.raises(RuntimeError, match="branch v1"):
        spec.check({})
    update_actions.STATE["status"] = dict(READY)
    with pytest.raises(RuntimeError, match="isn't the update"):
        spec.check(spec.example)  # the usertest's example never installs
    spec.check({})  # ready: no complaint
    launched = []
    monkeypatch.setattr(update_actions, "launch", lambda *extra: launched.append(extra))
    assert "0.1.30" in spec.run({}) and launched == [()]
    update_actions.STATE["status"] = {}


def test_install_runs_outside_jarvis(monkeypatch):
    """update.py runs in its own systemd unit, so Jarvis's restart can't stop it."""
    ran = []
    monkeypatch.setattr(update_actions.shutil, "which", lambda name: "/usr/bin/systemd-run")
    monkeypatch.setattr(update_actions.subprocess, "run", lambda argv, **kw: ran.append(argv))
    update_actions.launch("--rollback")
    assert ran[0][:4] == ["systemd-run", "--user", "--unit=jarvis-update", "--collect"]
    assert ran[0][-2:] == [str(update_actions.ROOT / "update.py"), "--rollback"]


@pytest.mark.parametrize(("words", "kind"), [
    ("update jarvis", "jarvis.update"), ("install the jarvis update", "jarvis.update"),
    ("is there a jarvis update", "jarvis.update_check"), ("are you up to date", "jarvis.update_check"),
    ("what version are you running", "jarvis.update_check"), ("undo the jarvis update", "jarvis.update_undo"),
    ("go back to the previous version", "jarvis.update_undo"),
    ("check for updates", "sys.updates"), ("update my system", "sys.update"),  # the system's packages: unchanged
])
def test_the_ways_of_asking(words, kind):
    from jarvis.brain.fastpath import control, rules

    assert rules.match(control.normalise(words))[0] == kind


# ---------- the update buttons (D244): the bar panel's footer and the web UI ----------

def test_the_updates_command_asks_github_only_when_told(monkeypatch):
    """Opening the panel or the web UI asks without fetching (instant); the Check update button fetches."""
    from jarvis.ipc.commands import Commands

    fetched = []
    monkeypatch.setattr(update_actions, "check", lambda fetch=True: fetched.append(fetch) or dict(READY))
    monkeypatch.setattr(update_actions, "history", lambda: {"runs": [{"result": "updated"}]})
    for check in (False, True):
        found = asyncio.run(Commands.cmd_updates(None, {"check": check}, "overlay"))
        assert found["status"]["new_version"] == "0.1.30" and found["runs"] == [{"result": "updated"}]
    assert fetched == [False, True]


def test_the_update_buttons_check_then_install_through_the_gate():
    """Both UIs: the panel opening / the page connecting looks without GitHub, the button checks GitHub, and once
    an update is ready it installs through `update_install` (v1.40: still the safety gate, the click is the yes),
    never by starting update.py itself."""
    root = update.ROOT
    link = (root / "ui/quickshell/JarvisLink.qml").read_text()
    footer = (root / "ui/quickshell/PanelFooter.qml").read_text()
    panel = (root / "ui/quickshell/Panel.qml").read_text()
    web = (root / "ui/web/src/jarvis.js").read_text()
    app = (root / "ui/web/src/App.vue").read_text()
    assert 'request("updates", {check: fetch}' in link and 'send("update_install"' in link
    assert "jarvis.checkUpdate(false)" in panel.split("onOpenedChanged:")[1].splitlines()[0]
    assert "p.jarvis.installUpdate()" in footer and "p.jarvis.checkUpdate(true)" in footer
    assert "PanelFooter { id: footer" in panel and "footer.actions" in panel
    assert 'api("updates", { check: fetchNow })' in web and 'api("update_install")' in web
    assert "checkUpdate(); // D244" in web  # every (re)connect, so the button goes after an update
    assert "checkUpdate(true)" in app and "installUpdate" in app and 'v-else-if="updateReady"' in app
    for text in (link, footer, panel, web, app):
        assert "/update.py" not in text and "systemd-run" not in text  # only named in comments


def test_an_update_that_changes_the_bar_panel_restarts_the_bar(repos, monkeypatch, tmp_path):
    """D244: the Omarchy bar keeps the panel files it loaded, so a new panel needs a bar restart; other updates
    leave the bar alone."""
    _, author, install = repos
    monkeypatch.setattr(update, "BAR_PLUGIN", tmp_path)  # "the bar panel is installed"
    monkeypatch.setattr(update.shutil, "which", lambda name: f"/usr/bin/{name}")
    ran = []
    real_run = update.subprocess.run

    def run(argv, **kw):
        """git runs for real; the bar's restart is only noted."""
        return ran.append(argv) if argv[0] == "omarchy-restart-shell" else real_run(argv, **kw)

    monkeypatch.setattr(update.subprocess, "run", run)
    release(author)  # only jarvis/__init__.py
    assert update.apply(say=lambda line: None)["result"] == "updated" and ran == []
    (author / "ui" / "quickshell").mkdir(parents=True)
    (author / "ui" / "quickshell" / "Panel.qml").write_text("// new panel\n")
    release(author, "0.1.31", "The update button")
    assert update.apply(say=lambda line: None)["result"] == "updated" and ran == [["omarchy-restart-shell"]]


def test_the_web_rails_update_labels_fit_under_the_key():
    """12-06: "Can't update" ran past the rail's edge; every label is at most 10 letters, like "Hands-free"."""
    import re

    app = (update.ROOT / "ui/web/src/App.vue").read_text()
    words = app[app.index("const updateWords"):app.index("const updateTip")]
    labels = re.findall(r'"([^"]+)"', words)
    assert {"Update", "Install", "No update"} <= set(labels) and all(len(label) <= 10 for label in labels)
