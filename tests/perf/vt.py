"""A tiny terminal emulator for the output tests: enough of VT100 to replay what `diff` and `scroll_diff` send
(cursor moves, SGR, OSC 8 links, scroll regions, scroll up/down) and compare the screens cell by cell. It also
records what hostile output could do: the window title (OSC 0/2), the clipboard (OSC 52) and bare controls."""

import re

from tuitela.render.text import clusters

TOKEN = re.compile(r"\x1b\[([?\d;]*)([ -/]*[@-~])|\x1b\]8;;(.*?)\x1b\\|([^\x00-\x1f\x7f-\x9f]+)"
                   r"|\x1b\](\d*);(.*?)(?:\x07|\x1b\\)|([\x00-\x1f\x7f-\x9f])", re.DOTALL)
TITLE, CLIPBOARD = ("0", "2"), "52"
BLANK_SGR = "0"


class Screen:
    def __init__(self, w: int, h: int) -> None:
        self.w, self.h = w, h
        self.rows = [self._blank_row() for _ in range(h)]
        self.x = self.y = 0
        self.sgr, self.link = BLANK_SGR, ""
        self.top, self.bottom = 0, h - 1
        self.title: str | None = None
        self.clipboard: str | None = None
        self.controls: list[str] = []  # C0/C1 control characters outside a known sequence

    def _blank_row(self) -> list[tuple[str, str, str]]:
        return [(" ", BLANK_SGR, "")] * self.w

    def feed(self, data: str) -> None:
        pos = 0
        while pos < len(data):
            m = TOKEN.match(data, pos)
            assert m is not None, f"unknown sequence at {data[pos:pos + 20]!r}"
            pos = m.end()
            if m[4] is not None:
                self._text(m[4])
            elif m[3] is not None:
                self.link = m[3]
            elif m[5] is not None:
                self._osc(m[5], m[6])
            elif m[7] is not None:
                self.controls.append(m[7])
            else:
                self._csi(m[1], m[2])

    def _osc(self, code: str, payload: str) -> None:
        if code in TITLE:
            self.title = payload
        elif code == CLIPBOARD:
            self.clipboard = payload

    def _text(self, s: str) -> None:
        for c, width in clusters(s):
            row = self.rows[self.y]
            row[self.x] = (c, self.sgr, self.link)
            if width == 2:
                row[self.x + 1] = ("", self.sgr, self.link)
            self.x += width

    def _csi(self, params: str, final: str) -> None:
        nums = [int(p) for p in params.split(";") if p.isdigit()]
        if final == "H":
            self.y, self.x = nums[0] - 1, nums[1] - 1
        elif final == "m":
            self.sgr = params
        elif final == "r":
            self.top, self.bottom = (nums[0] - 1, nums[1] - 1) if nums else (0, self.h - 1)
            self.x = self.y = 0
        elif final in "ST":
            self._scroll(nums[0] if nums else 1, up=final == "S")
        # anything else (synchronized output, cursor shape, show/hide) does not change the cells

    def _scroll(self, n: int, up: bool) -> None:
        band = self.rows[self.top:self.bottom + 1]
        blank = [[(" ", self.sgr, "")] * self.w for _ in range(n)]
        band = band[n:] + blank if up else blank + band[:-n]
        self.rows[self.top:self.bottom + 1] = band[:self.bottom + 1 - self.top]

    def cells(self) -> list[list[tuple[str, str, str]]]:
        return [list(row) for row in self.rows]
