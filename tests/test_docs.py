"""Keep the documentation in docs/ consistent with the code.

The docs are used at the thesis defense and by the reviewer, so every test, file and decision
they point to must actually exist. These checks fail as soon as a rename leaves the docs behind.
"""

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = sorted((ROOT / "docs").glob("*.md"))


def _all_docs_text() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in DOCS)


def _test_function_names() -> set[str]:
    names = set()
    for path in (ROOT / "tests").glob("test_*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                names.add(node.name)
    return names


def test_docs_exist():
    assert len(DOCS) >= 8


def test_every_test_named_in_docs_exists():
    mentioned = set(re.findall(r"`(test_\w+)`", _all_docs_text()))
    assert mentioned, "docs should point to tests as evidence"
    assert mentioned - _test_function_names() == set()


def test_every_code_path_named_in_docs_exists():
    mentioned = set(
        re.findall(r"`((?:common|server|client|tests|tools)/[\w/]+\.py)`", _all_docs_text())
    )
    assert mentioned
    assert {p for p in mentioned if not (ROOT / p).is_file()} == set()


def test_every_deployment_file_named_in_docs_exists():
    mentioned = set(re.findall(r"`(deploy/[\w./-]+|Dockerfile)`", _all_docs_text()))
    assert {"deploy/Caddyfile", "deploy/docker-compose.yml", "Dockerfile"} <= mentioned
    assert {p for p in mentioned if not (ROOT / p).is_file()} == set()


def test_every_decision_reference_is_in_the_register():
    register = (ROOT / "docs" / "06-decyzje.md").read_text(encoding="utf-8")
    defined = set(re.findall(r"^\| (D-\d+) \|", register, flags=re.MULTILINE))
    referenced = set(re.findall(r"\bD-\d+\b", _all_docs_text()))
    assert referenced - defined == set()


@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.name)
def test_relative_links_in_docs_point_to_existing_files(path):
    links = re.findall(r"\]\(([^)#:]+)(?:#[^)]*)?\)", path.read_text(encoding="utf-8"))
    missing = [link for link in links if not (path.parent / link).exists()]
    assert missing == []
