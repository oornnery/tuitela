"""Breadcrumbs, Paginator and Stepper with callbacks; Header(busy=True); Footer() and Help() with no arguments."""

from tuitela import App, Model, Update, col, render
from tuitela.testing import Tester
from tuitela.widgets.feedback.paginator import Paginator
from tuitela.widgets.feedback.stepper import Stepper
from tuitela.widgets.frame.breadcrumbs import Breadcrumbs
from tuitela.widgets.frame.footer import Footer, Help
from tuitela.widgets.frame.header import Header

PARTS = ("home", "docs", "guide")
STEPS = ("Account", "Address", "Payment")


class Wizard(Model):
    crumb: int = -1
    page: int = 0
    step: int = 0


def go_to(m: Wizard, i: int) -> Wizard:
    return m.set(crumb=i)


def set_page(m: Wizard, page: int) -> Wizard:
    return m.set(page=page)


def set_step(m: Wizard, step: int) -> Wizard:
    return m.set(step=step)


def view(m: Wizard):
    return col(Breadcrumbs(PARTS, on_pick=go_to, id="crumbs"), Paginator(m.page, 4, on_change=set_page, id="pages"),
               Stepper(STEPS, m.step, on_change=set_step, id="steps"), Footer())


def make() -> Tester:
    return Tester(App(Wizard(), Update(), view), (50, 5))


def test_breadcrumbs_pick_with_a_click_or_with_the_keys():
    t = make()
    t.click(("crumbs", 1))
    assert t.model.crumb == 1
    t.press("left", "enter")
    assert t.model.crumb == 0
    t.press("end", " ")
    assert t.model.crumb == 2
    assert "←/→ move" in t.screen()  # the focused widget's keys in the footer


def test_paginator_changes_with_arrows_and_dots():
    t = make()
    t.press("tab", "right", "right", "l")
    assert t.model.page == 3
    t.press("right")
    assert t.model.page == 3
    t.click(("pages", 1))
    assert t.model.page == 1


def test_stepper_changes_with_arrows_and_clicks():
    t = make()
    t.press("tab", "tab", "right")
    assert t.model.step == 1
    t.click(("steps", 2))
    assert t.model.step == 2
    t.press("left", "left", "left")
    assert t.model.step == 0


def header_view(m: Wizard):
    return col(Header("app", busy=True), Help())


def test_a_busy_header_spins_by_itself_and_help_reads_the_app():
    t = Tester(App(Wizard(), Update(), header_view), (30, 2))
    assert t.app._last.refresh is not None
    assert "q quit" in t.screen()
    assert render(Help(), 20, 1).lines()[0].strip() == ""
