"""The reference in docs/ is written from the demo: one section per page with its description, its image (an
animation of the page being used, or a still when nothing on it moves) and its sample, and an index of the public
names the samples use. `TUITELA_UPDATE_SNAPSHOTS=1` rewrites the Markdown; the images are drawn apart, and a page
without one fails here."""

from __future__ import annotations

import inspect
import os
import re
import sys
from pathlib import Path

import pytest

import tuitela
from tuitela import demo
from tuitela.demo.page import GROUPS, Page
from tuitela.render.node import Node

DOCS = Path(__file__).parents[2] / "docs"
START, END = "<!-- reference: written by tests/docs/test_reference.py -->", "<!-- reference: end -->"
EXAMPLE = {"Terminal": "images/terminal-demo.gif"}  # a page shown by an example's animation, not by its own image
FORMATS = ("gif", "svg")  # a page's image: the animation when it has one, else the still


def slug(text: str) -> str:
    """ "Layout extras" -> "layout-extras": a file name."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def anchor(heading: str) -> str:
    """The link GitHub gives a heading: lower case, punctuation removed, spaces as hyphens."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def image(page: Page) -> str:
    """The page's image, as a path from docs/: the first of FORMATS that exists (the still's name when none does)."""
    if page.name in EXAMPLE:
        return EXAMPLE[page.name]
    paths = [f"images/pages/{slug(f'{page.group} {page.name}')}.{kind}" for kind in FORMATS]
    return next((path for path in paths if (DOCS / path).exists()), paths[-1])


COMMENT = re.compile(r"(^|\s{2,})#.*", re.MULTILINE)  # a `#` inside a string has no spaces before it


def used(name: str, code: str) -> bool:
    """`name` is in the code: a class or a constant as a word, a function where it is called (a sample's own
    `def run(...)` or `on_pick=run` is not the library's `run`)."""
    if name[0].islower():
        return bool(re.search(rf"(?<![\w.]){name}\(", code)) and f"def {name}(" not in code
    return bool(re.search(rf"(?<![\w.]){name}\b", code))


def names_in(sample: str) -> list[str]:
    code = COMMENT.sub("", sample)
    return sorted((name for name in tuitela.__all__ if used(name, code)), key=str.lower)


SHOWN = {page.name: names_in(page.code) for page in demo.PAGES}  # the public names in each page's sample


def section(page: Page) -> str:
    module = sys.modules[page.view.__module__]
    source = page.view.__module__.replace(".", "/") + ".py"
    names = ", ".join(f"`{name}`" for name in SHOWN[page.name])
    return "\n".join((
        f"## {page.name}", "",
        inspect.getdoc(module) or page.about, "",
        f"![{page.name}]({image(page)})", "",
        "```python", page.code.strip("\n"), "```", "",
        f"Names in the sample: {names}.", "",
        f"The whole page: [{source}](../{source}).", "",
    ))


def group_doc(group: str) -> str:
    links = " · ".join(f"**{g}**" if g == group else f"[{g}]({slug(g)}.md)" for g in GROUPS)
    head = (f"# {group}", "",
            (f"The {group} pages of the demo (`uv run tuitela`): what each one shows, how it looks and the code "
             "behind it."), "",
            f"[Back to the gallery](README.md) · {links}", "")
    return "\n".join((*head, *(section(page) for page in demo.PAGES if page.group == group)))


def index() -> str:
    """The block of docs/README.md between START and END: the group pages and where each public name is shown."""
    groups = " · ".join(f"[{g}]({slug(g)}.md)" for g in GROUPS)
    rows = []
    for name in sorted(tuitela.__all__, key=str.lower):
        pages = [f"[{p.name}]({slug(p.group)}.md#{anchor(p.name)})" for p in demo.PAGES if name in SHOWN[p.name]]
        if pages:
            rows.append(f"| `{name}` | {' · '.join(pages)} |")
    return "\n".join((
        START, "",
        "## Reference", "",
        ("Every page of the demo, with what it shows, an animation of it in use (a still when nothing on it "
         "moves) and its sample code, one file per group:"), "",
        groups, "",
        "Where each name of the public API is shown:", "",
        "| Name | Pages |", "|---|---|", *rows, "",
        END,
    ))


def check(path: Path, expected: str, current: str | None = None) -> None:
    """The file (or `current`, a part of it) is what the demo says; the update variable rewrites it."""
    whole = path.read_text(encoding="utf-8") if path.exists() else ""
    current = whole if current is None else current
    if os.environ.get("TUITELA_UPDATE_SNAPSHOTS") and current != expected:
        path.write_text(whole.replace(current, expected) if whole else expected, encoding="utf-8")
        return
    assert current == expected, f"{path.name} is behind the demo: TUITELA_UPDATE_SNAPSHOTS=1 rewrites it"


@pytest.mark.parametrize("group", GROUPS)
def test_a_group_page_says_what_the_demo_pages_say(group: str):
    check(DOCS / f"{slug(group)}.md", group_doc(group))


def test_the_gallery_lists_the_groups_and_where_each_name_is_shown():
    gallery = (DOCS / "README.md").read_text(encoding="utf-8")
    check(DOCS / "README.md", index(), gallery[gallery.index(START): gallery.index(END) + len(END)])


def test_every_page_has_its_image():
    missing = [image(page) for page in demo.PAGES if not (DOCS / image(page)).exists()]
    assert not missing, f"no image for: {missing} (the shots script draws them)"


def test_every_public_node_is_in_a_sample():
    samples = {name for names in SHOWN.values() for name in names}
    nodes = {name for name in tuitela.__all__
             if inspect.isclass(getattr(tuitela, name)) and issubclass(getattr(tuitela, name), Node)}
    assert nodes - samples == set()


def test_a_page_has_one_image_only():
    twice = [slug(f"{page.group} {page.name}") for page in demo.PAGES
             if all((DOCS / f"images/pages/{slug(f'{page.group} {page.name}')}.{kind}").exists() for kind in FORMATS)]
    assert not twice, f"an animation and a still of the same page: {twice}"
