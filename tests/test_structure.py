"""Project structure tests: enforce the architecture rules."""

import ast
import importlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("package", ["common", "server", "client", "client.core", "client.gui"])
def test_packages_are_importable(package):
    importlib.import_module(package)


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def _violations(directory: str, forbidden: tuple[str, ...]) -> list[str]:
    found = []
    for path in (ROOT / directory).rglob("*.py"):
        for module in _imported_modules(path):
            if module.startswith(forbidden):
                found.append(f"{path.relative_to(ROOT)}: {module}")
    return found


def test_client_logic_does_not_depend_on_gui():
    """client/core must not import client.gui or PySide6."""
    assert _violations("client/core", ("client.gui", "PySide6")) == []


def test_shared_code_does_not_depend_on_client_or_server():
    assert _violations("common", ("client", "server")) == []
