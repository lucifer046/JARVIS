# Contributing to Jarvis

Thank you for helping. This page is the short version; the full rules are in [AGENTS.md](AGENTS.md), and they apply
to people and AI tools alike.

## Set up

```bash
git clone https://github.com/lucifer046/JARVIS.git && cd JARVIS
python setup.py             # libraries, browser control, ~/.jarvis, models, the web UI, the git hooks
python setup.py --desktop   # once: keyboard shortcuts, the bar panel, "Jarvis" in the app launcher
python run.py               # start Jarvis (on a fresh clone it runs setup first)
python run.py doctor        # check the machine
python run.py ui            # open the web UI, logged in
python run.py ctl watch     # every event live, in another terminal
```

Optional: `python setup.py --gesture` (hand gestures), `--voice phonon|supertonic|auto` (the voice model),
`--service` (start at login), `--whatsapp` (let Chrome talk to Jarvis).

Python 3.13 and 3.14 must both work. Everything Jarvis saves goes in `~/.jarvis/`, never in the project folder.

No Omarchy computer at hand? The container image has Jarvis installed in a clean Arch Linux, for the tests and the
commands: `podman run --rm ghcr.io/lucifer046/jarvis uv run pytest -q` (Docker works the same way; the image is built
from [Containerfile](Containerfile)). A container has no microphone or desktop, so it isn't a working assistant.

## Before you open a pull request

1. **Bugs first.** Open bugs in [docs/fixes/BUGS.md](docs/fixes/BUGS.md) are fixed before new features.
2. **Tests pass:** `uv run pytest` and `uv run ruff check .`. For the phone app: `python usertests/phone_app.py`.
3. **Every change has a test,** and every feature has a run-by-hand check in `usertests/`.
4. **Comments explain why.** Every file and function has a short docstring (see AGENTS.md, section 1b).
5. **No file over 600 lines.** Split by feature, not by technical layer.
6. **Machine-changing actions go through the safety gate** (`jarvis/actions/`), never straight from a brain or a UI.
7. **Nothing personal.** No real names, contacts, groups, places, addresses or quotes in code, tests, docs or
   commit messages; use made-up examples. The privacy check (`privacy_check.py`) runs before every commit and push.
8. **Design changes** get a numbered entry in [docs/overview/decisions.md](docs/overview/decisions.md), and the docs
   they affect are updated in the same change.

## Shipping a release

A push to `main` updates nobody: installs and the phone app update only to a **published release**. Raise the
version in `jarvis/__init__.py` and `mobile/pubspec.yaml`, tag it on `main` (`v0.1.N`), publish the release with
`jarvis-android-arm64.apk` and its SHA-256 attached, and push the container image (`ghcr.io/lucifer046/jarvis`, the
version and `latest` tags). Every install sees it within 6 hours. Build the APK with
`python usertests/phone_app.py --build`: it stops unless the APK is signed with the release key
(`mobile/release-cert.sha256`), because Android updates an app only with the same key. The full checklist is in
AGENTS.md, section 7c.

## Branches

- `main` is what every install updates from. Only finished, tested work is merged there.
- `v1` is where version 1 is developed. Open pull requests against `v1`.

## Reporting bugs and ideas

Use the issue forms: **Bug report** or **Feature request**. Remove personal details from logs before you paste
them. Security problems: see [SECURITY.md](SECURITY.md); please don't open a public issue for those.

## Licence

By contributing, you agree that your contribution is licensed under the same terms as the project: MIT or
GPL-3.0, at the user's choice (see [LICENSE-MIT](LICENSE-MIT) and [LICENSE-GPL-3.0](LICENSE-GPL-3.0)).
