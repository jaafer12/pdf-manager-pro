# -*- coding: utf-8 -*-
"""
Write page numbers on the pages of a PDF.

The numbers are real text, not pictures, so they print sharp and add next to
nothing to the file. put_number() is used by the file and by the window's
preview alike, so what the preview shows is what the page gets.

Design & development: Jaafer Sabah
"""

import os

import fitz

from core import locked

FONT = "helv"
CAPITAL = 0.72                      # height of a figure, as part of its size
POINTS_PER_MM = 72 / 25.4

# How a number can look. {n} is the number, {last} the last one written.
LOOKS = {
    "plain": "{n}",
    "dashes": "- {n} -",
    "word": "Page {n}",
    "of": "{n} / {last}",
}
SIDES = ("left", "center", "right", "outside")


def number_text(look, number, last):
    return LOOKS[look].format(n=number, last=last)


def numbers_for(total, from_page=1, first=1):
    """{page index: its number}, starting on from_page (counted from 1)."""
    return {index: first + index - (from_page - 1)
            for index in range(from_page - 1, total)}


def side_for(side, index):
    """Where 'outside' is on this page: the edge away from the binding, when
    printed on both sides. Page 1 is a front, so it is on the right there."""
    if side == "outside":
        return "right" if index % 2 == 0 else "left"
    return side


def put_number(page, text, size=11, top=False, side="center", edge_mm=10):
    """Write text on the page as it is seen, turned or not."""
    edge = edge_mm * POINTS_PER_MM
    width, height = page.rect.width, page.rect.height
    room = fitz.get_text_length(text, fontname=FONT, fontsize=size)
    x = {"left": edge, "right": width - edge - room}.get(
        side, (width - room) / 2)
    y = edge + size * CAPITAL if top else height - edge
    # Placed in the page's own unturned coordinates.
    page.insert_text(fitz.Point(x, y) * page.derotation_matrix, text,
                     fontsize=size, fontname=FONT, rotate=page.rotation)


def _give_each_page_its_own(doc):
    """Some files list one page object in several places. A number written
    on it would show in all of them, one on top of the other."""
    seen = set()
    for index in range(doc.page_count):
        xref = doc.page_xref(index)
        if xref in seen:
            doc.fullcopy_page(index, index)
            doc.delete_page(index + 1)
            xref = doc.page_xref(index)
        seen.add(xref)


def add_page_numbers(input_path, output_path, look="plain", size=11,
                     top=False, side="center", edge_mm=10,
                     from_page=1, first=1, progress_callback=None):
    if os.path.abspath(input_path) == os.path.abspath(output_path):
        raise ValueError("Input and output paths cannot be the same.")

    doc = locked.open_pdf(input_path)
    try:
        lock = locked.lock_of(doc)
        _give_each_page_its_own(doc)
        numbers = numbers_for(doc.page_count, from_page, first)
        last = max(numbers.values(), default=first)
        for done, (index, number) in enumerate(numbers.items(), 1):
            page = doc[index]
            # A page that leaves its drawing scaled or turned would do the
            # same to the number written after it.
            page.wrap_contents()
            put_number(page, number_text(look, number, last), size, top,
                       side_for(side, index), edge_mm)
            if progress_callback and done % 10 == 0:
                progress_callback(done, len(numbers))
        # A locked file comes out locked, with its own password.
        locked.save(doc, output_path, lock, locked.password_for(input_path),
                    garbage=3, deflate=True)
    finally:
        doc.close()
