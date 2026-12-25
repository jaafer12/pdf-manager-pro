# -*- coding: utf-8 -*-
"""
Let the window's own thread in while pages are drawn on another.

PyMuPDF keeps Python's lock while it draws a page, and a thread that never
waits never gives it up for long, so the window could only run now and then
between pages. Measured on 100 pages of drawings: the Rearrange window froze
for up to 973 ms at a time and its pictures all arrived at the end; the main
window stalled for 350-400 ms at a time while its thumbnails were drawn,
because it paused only once every 25 pages.

A pause after every page cost too much on a long document, so the rest
comes after the first page -- so the first pictures show at once -- then after
every 25 pages as before, and also after every 30 ms of drawing, which is what
bounds the freeze when the pages are slow to draw. Each rest is 10 ms.

Design & development: Jaafer Sabah
"""
import time

EVERY = 0.03        # seconds of drawing between rests, at most
PAGES = 25          # pages between rests, at most
# Long enough for the window to catch up on the pictures already sent. A
# millisecond let it in but not through them all: its longest wait on 150
# scanned pages was 372 ms, against 44 ms at 10 ms, for the same total time
# as 5 ms.
REST = 0.01


class Breather:
    """Call after each page; rests only when it is time to."""

    def __init__(self, every: float = EVERY, pages: int = PAGES):
        self.every = every
        self.pages = pages
        self._count = 0
        self._last = time.perf_counter()

    def __call__(self) -> None:
        self._count += 1
        now = time.perf_counter()
        if self._count % self.pages == 1 or now - self._last >= self.every:
            time.sleep(REST)
            self._last = time.perf_counter()
