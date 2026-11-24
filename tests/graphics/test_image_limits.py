"""Image limits: a "box" shrink of a large bitmap samples a bounded grid of source pixels (a path that is not a
regular file is tested with the explorer preview, in a thread, since opening a pipe would block)."""

from tuitela import Bitmap
from tuitela.graphics import image

RED, BLUE = bytes((255, 0, 0, 255)), bytes((0, 0, 255, 255))


def halves(width: int, height: int) -> Bitmap:
    """Red on the left half, blue on the right."""
    line = RED * (width // 2) + BLUE * (width - width // 2)
    return Bitmap(width, height, line * height)


def test_a_big_box_shrink_keeps_the_colors_and_reads_a_bounded_sample(monkeypatch):
    seen = []
    average = image._box_average

    def counted(bmp, xs, ys):
        seen.append((xs[1] - xs[0]) * (ys[1] - ys[0]))
        return average(bmp, xs, ys)

    monkeypatch.setattr(image, "_box_average", counted)
    small = halves(800, 600).resize(2, 1, method="box")
    assert small.pixel(0, 0) == (255, 0, 0, 255) and small.pixel(1, 0) == (0, 0, 255, 255)
    assert max(seen) <= image.BOX_SAMPLES ** 2  # not the 240 000 pixels under each output pixel


def test_a_small_box_shrink_still_averages_every_pixel():
    mixed = Bitmap(2, 1, RED + BLUE).resize(1, 1, method="box")
    assert mixed.pixel(0, 0) == (128, 0, 128, 255)

