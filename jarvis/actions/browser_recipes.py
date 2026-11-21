"""Recipes (browser.md §6, v1.23): a browser task that worked, saved and replayed without any model call.

    "remember this as attendance"  -> browser.recipe_save {name}: the steps of the task just done (by role and
                                      accessible name, never by id) and the page it started on
    "run attendance"               -> browser.recipe_run {name}: open that page, then each step on a FRESH look,
                                      checking every step changed the page (its postcondition)
    "what recipes do I have"       -> browser.recipes
A step whose control has gone stops the replay and says which step (the brain can then do the rest step by step,
self-healing); a recipe that fails twice is retired and must be done (and saved) again. Recipes live in
~/.jarvis/data/recipes.json; they hold only what you did (including words you typed), never page content.
"""

import json
import re

from jarvis.actions import browser, browser_agent
from jarvis.actions.registry import Spec, register
from jarvis.browser import act, look, obu, page
from jarvis.core import paths

RETIRE_AFTER = 2  # failed replays before a recipe is dropped


def _file():
    """~/.jarvis/data/recipes.json."""
    return paths.folder("data") / "recipes.json"


def load() -> dict:
    """Every saved recipe: name -> {start, steps, failures}."""
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_all(recipes: dict) -> None:
    """Write the recipes back."""
    paths.write_text_atomic(_file(), json.dumps(recipes, indent=1, ensure_ascii=False))


def _key(name: str) -> str:
    """'Check Attendance!' -> 'check attendance' (how recipes are named and found)."""
    return " ".join(re.findall(r"[a-z0-9]+", name.lower()))


def _save(args: dict) -> str:
    """Save the browser task just done (its recorded steps) under a name."""
    name = _key(str(args.get("name") or ""))
    if not name:
        raise ValueError("a recipe needs a name")
    steps, start = list(browser_agent.TASK["steps"]), str(browser_agent.TASK["start"])
    if not steps or not start:
        raise LookupError("there is no browser task to remember yet (do it once, then ask me to remember it)")
    recipes = load()
    recipes[name] = {"start": start, "steps": steps, "failures": 0}
    _save_all(recipes)
    return f"Remembered \"{name}\": {len(steps)} step{'s' if len(steps) != 1 else ''}."


def _find(snap: page.Snapshot, role: str, name: str) -> str | None:
    """The ref with this role and name in a fresh snapshot: the exact name first, then ignoring case."""
    for test in (lambda n: n == name, lambda n: n.lower() == name.lower()):
        for ref, label in snap.labels.items():
            got_role, _, got_name = label.partition(" ")
            if got_role == role and test(got_name.strip('"')):
                return ref
    return None


def _run(args: dict) -> str:
    """Replay a recipe in a new Jarvis tab, step by step on fresh looks. Stops (and counts a failure) at the first
    step that can't be found or doesn't change the page."""
    name = _key(str(args.get("name") or ""))
    recipes = load()
    if name not in recipes:
        known = ", ".join(sorted(recipes)) or "none yet"
        raise LookupError(f"I have no recipe called \"{name}\" (I have: {known})")
    recipe = recipes[name]
    browser._open({"url": recipe["start"], **({"profile": args["profile"]} if args.get("profile") else {})})
    profile, tab = browser.CURRENT["profile"], browser.CURRENT["tab"]
    for number, step in enumerate(recipe["steps"], 1):
        before = look.fingerprint(profile, tab)
        snap = page.snapshot(obu.cdp(profile, tab, "Accessibility.getFullAXTree").get("nodes", []), profile, tab)
        ref = _find(snap, step["role"], step["name"])
        if ref is None:
            return _failed(name, recipes, f"step {number} ({step['role']} \"{step['name']}\") isn't on the page")
        if step["do"] == "click":
            act.click(*page.resolve(ref))
        else:
            act.type_into(*page.resolve(ref), step["text"])
            if step.get("submit"):
                act.press(profile, tab, "Enter")
        obu.wait_ready(profile, tab, timeout=browser_agent.SETTLE_S)
        if step["do"] == "click" and look.fingerprint(profile, tab) == before:
            return _failed(name, recipes, f"step {number} ({step['role']} \"{step['name']}\") changed nothing")
    recipe["failures"] = 0
    _save_all(recipes)
    title = str(obu.evaluate(profile, tab, "document.title", timeout=5) or "")[:60]
    return f"Done \"{name}\" ({len(recipe['steps'])} steps). Now on: {title}."


def _failed(name: str, recipes: dict, why: str) -> str:
    """Count a failed replay; retire the recipe after RETIRE_AFTER. The words tell the brain to carry on by hand."""
    recipes[name]["failures"] = recipes[name].get("failures", 0) + 1
    retired = recipes[name]["failures"] >= RETIRE_AFTER
    if retired:
        del recipes[name]
    _save_all(recipes)
    tail = " It failed twice, so I forgot it: do it again and ask me to remember it." if retired else ""
    raise RuntimeError(f"recipe \"{name}\" stopped: {why}. The page is open: carry on step by step.{tail}")


def _list(_args: dict) -> str:
    """'attendance (3 steps, starts at erp.college.edu) …'."""
    recipes = load()
    if not recipes:
        return "No recipes yet. Do a browser task, then say \"remember this as …\"."
    return "\n".join(f"{name} ({len(r['steps'])} steps, starts at {re.sub(r'^https?://', '', r['start'])[:40]})"
                     for name, r in sorted(recipes.items()))


def _forget(args: dict) -> str:
    """Delete a recipe."""
    name, recipes = _key(str(args.get("name") or "")), load()
    if recipes.pop(name, None) is None:
        raise LookupError(f"I have no recipe called \"{name}\"")
    _save_all(recipes)
    return f"Forgot \"{name}\"."


def _risk(args: dict) -> str:
    """A recipe that presses Send / Pay / Delete … asks at every level, like that click would; one that clicks
    add-to-cart on a shop is refused."""
    recipe = load().get(_key(str(args.get("name") or "")), {})
    labels = [f'{s.get("role")} "{s.get("name")}"' for s in recipe.get("steps", []) if s.get("do") == "click"]
    if any(browser_agent.skills.shopping_stop(recipe.get("start", ""), label) for label in labels):
        return "deny"
    return "always" if any(browser_agent._risky(label) for label in labels) else "change"


register(Spec(kind="browser.recipe_save", title="Remember the browser task as a recipe", risk="change", run=_save,
              describe=lambda a: f"remember this browser task as \"{a.get('name', '')}\"", args={"name": "its name"},
              example={"name": "test recipe"}))
register(Spec(kind="browser.recipe_run", title="Run a saved browser recipe", risk="change", run=_run, risk_of=_risk,
              describe=lambda a: f"run the recipe \"{a.get('name', '')}\"",
              args={"name": "its name", "profile": "optional: Chrome profile"}, example={"name": "test recipe"}))
register(Spec(kind="browser.recipes", title="List browser recipes", risk="read", run=_list,
              describe=lambda a: "list the browser recipes", example={}))
register(Spec(kind="browser.recipe_forget", title="Forget a browser recipe", risk="change", run=_forget,
              describe=lambda a: f"forget the recipe \"{a.get('name', '')}\"", args={"name": "its name"},
              example={"name": "test recipe"}))
