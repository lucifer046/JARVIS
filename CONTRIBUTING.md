# Contributing to Jarvis

Thank you for helping. This page is the short version; the full rules are in [AGENTS.md](AGENTS.md), and they apply
to people and AI tools alike.

## Set up

```bash
git clone https://github.com/lucifer046/JARVIS.git && cd JARVIS
python setup.py             # libraries, browser control, ~/.jarvis, models, the web UI, the git hooks
python run.py doctor        # check the machine
```

Python 3.13 and 3.14 must both work. Everything Jarvis saves goes in `~/.jarvis/`, never in the project folder.

No Omarchy computer at hand? The container image has Jarvis installed in a clean Arch Linux, for the tests and the
commands: `podman run --rm ghcr.io/lucifer046/jarvis uv run pytest -q`.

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

## Branches

- `main` is what every install updates from. Only finished, tested work is merged there.
- `v1` is where version 1 is developed. Open pull requests against `v1`.

## Reporting bugs and ideas

Use the issue forms: **Bug report** or **Feature request**. Remove personal details from logs before you paste
them. Security problems: see [SECURITY.md](SECURITY.md); please don't open a public issue for those.

## Licence

By contributing, you agree that your contribution is licensed under the same terms as the project: MIT or
GPL-3.0, at the user's choice (see [LICENSE-MIT](LICENSE-MIT) and [LICENSE-GPL-3.0](LICENSE-GPL-3.0)).
