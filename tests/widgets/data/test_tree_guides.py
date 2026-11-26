"""Tree guides: the lines that join a node to its parent, in each variant."""

from typing import get_args

import pytest

from tuitela.render.node import render_to_string
from tuitela.render.options import TreeGuides
from tuitela.widgets.data.tree import Tree, TreeNode, TreeState

ROOTS = (TreeNode("src", (TreeNode("lib", (TreeNode("x.py"),), key="lib"), TreeNode("app.py"))), TreeNode("README"))
OPEN = frozenset({"src", "lib"})
DRAWN = {
    "normal": ("├─ ", "└─ ", "│  "),
    "bold": ("┣━ ", "┗━ ", "┃  "),
    "double": ("╠═ ", "╚═ ", "║  "),
    "ascii": ("|- ", "`- ", "|  "),
    "none": ("   ", "   ", "   "),
}


def lines(guides: str) -> list[str]:
    tree = Tree(TreeState(ROOTS, expanded=OPEN), guides=guides)  # ty: ignore[invalid-argument-type]
    return render_to_string(tree, 24, 5).split("\n")


@pytest.mark.parametrize("guides", get_args(TreeGuides))
def test_each_guide_style_draws_its_lines(guides):
    branch, last, through = DRAWN[guides]
    out = lines(guides)
    assert out[1].startswith(f"  {branch}▾ lib")
    assert out[2].startswith(f"  {through}{last}  x.py")
    assert out[3].startswith(f"  {last}  app.py")


def test_the_default_guides_stay_as_they_were():
    assert lines("normal") == render_to_string(Tree(TreeState(ROOTS, expanded=OPEN)), 24, 5).split("\n")


def test_an_unknown_guide_style_is_refused():
    with pytest.raises(ValueError, match="guides"):
        Tree(ROOTS, guides="wavy")  # ty: ignore[invalid-argument-type]
