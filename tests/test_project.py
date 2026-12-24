"""Checks on the project as a whole."""

import ast

import pytest
from conftest import ROOT

from app.text import TEXT


def test_both_languages_have_every_label():
    assert TEXT["en"].keys() == TEXT["ja"].keys()


@pytest.mark.parametrize(
    ("folder", "forbidden"), [("engine", {"app"}), ("parts", {"app", "engine"})]
)
def test_arrows_only_point_down(folder, forbidden):
    """The engine never imports the app, and the parts never import the engine."""
    for path in (ROOT / folder).glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            for name in names:
                assert name.split(".")[0] not in forbidden, f"{path.name} imports {name}"
