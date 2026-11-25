"""The Basics pages of the gallery that run on their own, without the shell around them."""

from tuitela.demo.pages.basics import frame


def test_frame_shows_headers_footers_rules_and_the_page_shortcuts(open_page):
    t = open_page(frame.PAGE)
    screen = t.screen()
    assert "app · 3 tasks" in screen and "v1.2" in screen and "● online" in screen
    assert "section" in screen and "═" in screen  # a Rule with a title, another with its own character
    assert "↑/↓ move" in screen  # Footer(pairs) and Help(pairs)
    assert "b busy" in screen  # Footer(): the shortcuts of the running app


def test_frame_busy_follows_the_key_and_the_switch(open_page):
    t = open_page(frame.PAGE)
    assert t.model.busy
    t.press("b")
    assert not t.model.busy
    t.click("busy")
    assert t.model.busy


def test_frame_dock_keeps_the_edges_around_the_body(open_page):
    lines = open_page(frame.PAGE).screen().splitlines()
    body = next(line for line in lines if "body" in line and "Dock(" not in line)
    assert body.index("left") < body.index("body") < body.index("right")
    assert "top" in lines[lines.index(body) - 1] and "bottom" in lines[lines.index(body) + 1]
