"""Every third-party package imported by src/miku is a declared runtime dependency."""

import ast
import re
import sys
import tomllib
from importlib.metadata import packages_distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def imported_top_level_modules() -> set[str]:
    modules: set[str] = set()
    for source in (ROOT / "src" / "miku").rglob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules.add(node.module.split(".")[0])
    return modules - set(sys.stdlib_module_names) - {"miku"}


def declared_runtime_distributions() -> set[str]:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    names = set()
    for spec in project["dependencies"]:
        match = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", spec)
        assert match is not None
        names.add(re.sub(r"[-_.]+", "-", match.group(0)).lower())
    return names


def test_direct_imports_are_declared_runtime_dependencies():
    mapping = packages_distributions()
    declared = declared_runtime_distributions()
    undeclared = {}
    for module in sorted(imported_top_level_modules()):
        distributions = {name.lower() for name in mapping.get(module, [])}
        assert distributions, f"cannot map imported module {module!r} to a distribution"
        if not distributions & declared:
            undeclared[module] = sorted(distributions)
    assert undeclared == {}


def test_expected_direct_dependencies_are_declared():
    assert {"anyio", "httpx2", "mcp", "pydantic", "starlette", "uvicorn"} <= (
        declared_runtime_distributions()
    )
