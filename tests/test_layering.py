"""Enforces AGENTS.md: import direction, the brain rule, and the file size limit."""

import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "jarvis"

# Lower number = lower layer. A file may import only from its own folder or lower layers.
# firstrun: doctor + wizard (firstrun_mac: their Mac part)
RANK = {"core": 0, "audio": 1, "stt": 2, "tts": 2, "hands": 3, "browser": 3, "whatsapp": 3,
        "actions": 4, "brain": 5, "services": 6, "ipc": 7, "firstrun_mac": 7.4, "firstrun": 7.5, "cli": 8}
MAX_LINES = 600


def python_files():
    return [p for p in PACKAGE.rglob("*.py") if "__pycache__" not in p.parts]


def jarvis_imports(file: Path):
    """Every 'jarvis.x.y' module this file imports (relative imports resolved)."""
    parts = file.relative_to(PACKAGE.parent).with_suffix("").parts
    for node in ast.walk(ast.parse(file.read_text())):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names if a.name.startswith("jarvis"))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = list(parts[: len(parts) - node.level])
                module = ".".join(base + ([node.module] if node.module else []))
            else:
                module = node.module or ""
            if module.startswith("jarvis"):
                yield module
                yield from (f"{module}.{a.name}" for a in node.names)


def layer(module_parts) -> str | None:
    return module_parts[1] if len(module_parts) > 1 and module_parts[1] in RANK else None


def test_imports_only_go_down():
    problems = []
    for file in python_files():
        own = layer(file.relative_to(PACKAGE.parent).with_suffix("").parts)
        if own is None:
            continue
        for module in jarvis_imports(file):
            other = layer(module.split("."))
            if other and other != own and RANK[other] >= RANK[own]:
                problems.append(f"{file.relative_to(PACKAGE.parent)} imports {module}")
    assert not problems, "imports going up or sideways:\n" + "\n".join(problems)


def test_only_orchestrator_is_used_outside_brain():
    problems = []
    for file in python_files():
        if "brain" in file.relative_to(PACKAGE).parts[:1]:
            continue
        for module in jarvis_imports(file):
            inside_brain = module.startswith("jarvis.brain.")
            if inside_brain and not module.startswith("jarvis.brain.orchestrator"):
                problems.append(f"{file.relative_to(PACKAGE.parent)} imports {module}")
    assert not problems, "use jarvis.brain.orchestrator instead:\n" + "\n".join(problems)


def test_no_file_over_limit():
    big = [f"{p.relative_to(PACKAGE.parent)}: {n}" for p in python_files()
           if (n := len(p.read_text().splitlines())) > MAX_LINES]
    assert not big, f"files over {MAX_LINES} lines (split by feature):\n" + "\n".join(big)


def test_whatsapp_and_browser_never_import_each_other():
    """D94: two separate features with their own extensions; neither may use the other's code."""
    problems = []
    for file in python_files():
        own = layer(file.relative_to(PACKAGE.parent).with_suffix("").parts)
        if own not in ("whatsapp", "browser"):
            continue
        other = "browser" if own == "whatsapp" else "whatsapp"
        problems += [f"{file.relative_to(PACKAGE.parent)} imports {m}" for m in jarvis_imports(file)
                     if m.startswith(f"jarvis.{other}")]
    assert not problems, "\n".join(problems)
