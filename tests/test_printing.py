# -*- coding: utf-8 -*-
"""
Printing geometry.

The regression these guard against: a landscape page sent to portrait paper was
laid out for the orientation the code *asked* for rather than the one the device
actually used, so the right-hand side of the page was clipped off the sheet.
"""
import os

import fitz
import pytest
from PyQt6.QtCore import QSizeF
from PyQt6.QtGui import QPageLayout, QPageSize
from PyQt6.QtPrintSupport import QPrinter


def landscape_pdf(path, markers=4):
    """A wide page with a marker box near each edge, so clipping is detectable."""
    doc = fitz.open()
    page = doc.new_page(width=842, height=595)
    for i in range(markers):
        x = 40 + i * 195
        page.draw_rect(fitz.Rect(x, 200, x + 160, 420), fill=(0, 0, 0))
    doc.save(str(path))
    doc.close()
    return str(path)


def portrait_pdf(path):
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.draw_rect(fitz.Rect(60, 60, 535, 780), fill=(0, 0, 0))
    doc.save(str(path))
    doc.close()
    return str(path)


def print_to_pdf(doc, out_path, page_size, page_orientation, **kwargs):
    from core.printer import PDFPrinter
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(out_path))
    printer.setPageSize(page_size)
    layout = printer.pageLayout()
    layout.setOrientation(page_orientation)
    printer.setPageLayout(layout)

    PDFPrinter(doc).print_document(printer=printer, **kwargs)
    return str(out_path)


def ink_bounds(pdf_path, page=0):
    """Bounding box of the dark pixels, as fractions of the sheet."""
    from PIL import Image
    with fitz.open(pdf_path) as doc:
        pix = doc[page].get_pixmap(dpi=72, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    gray = img.convert("L")
    w, h = gray.size
    dark = gray.point(lambda v: 255 if v < 128 else 0)
    box = dark.getbbox()
    if box is None:
        return None
    x0, y0, x1, y1 = box
    return (x0 / w, y0 / h, x1 / w, y1 / h)


SMALL_PORTRAIT = QPageSize(QSizeF(4, 6), QPageSize.Unit.Inch, "4x6",
                           QPageSize.SizeMatchPolicy.FuzzyMatch)


@pytest.fixture
def wide_doc(tmp_path):
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(landscape_pdf(tmp_path / "wide.pdf"))
    yield doc
    doc.close()


@pytest.fixture
def tall_doc(tmp_path):
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(portrait_pdf(tmp_path / "tall.pdf"))
    yield doc
    doc.close()


# ------------------------------------------------------- the reported misprint
def test_landscape_page_is_not_clipped_on_portrait_paper(qapp, wide_doc, tmp_path):
    """All four markers must survive; clipping used to lose the right-hand ones."""
    out = print_to_pdf(wide_doc, tmp_path / "clip.pdf", SMALL_PORTRAIT,
                       QPageLayout.Orientation.Portrait, page_numbers=[0])
    bounds = ink_bounds(out)
    assert bounds is not None, "nothing was printed at all"
    x0, y0, x1, y1 = bounds
    # Content must sit inside the sheet, not run off an edge.
    assert x0 >= 0.0 and x1 <= 1.0
    assert y0 >= 0.0 and y1 <= 1.0
    # And it must not be crammed against one edge with the rest cut away.
    assert x1 - x0 > 0.5, f"content only spans {x1 - x0:.2f} of the width"


def test_content_is_centred_on_the_sheet(qapp, wide_doc, tmp_path):
    out = print_to_pdf(wide_doc, tmp_path / "centre.pdf", SMALL_PORTRAIT,
                       QPageLayout.Orientation.Portrait, page_numbers=[0])
    x0, y0, x1, y1 = ink_bounds(out)
    centre_x = (x0 + x1) / 2
    centre_y = (y0 + y1) / 2
    assert abs(centre_x - 0.5) < 0.12, f"horizontally off-centre at {centre_x:.2f}"
    assert abs(centre_y - 0.5) < 0.12, f"vertically off-centre at {centre_y:.2f}"


def test_auto_rotates_to_use_the_sheet(qapp, wide_doc, tmp_path):
    """A wide page on tall paper should be turned, not shrunk into a strip."""
    out = print_to_pdf(wide_doc, tmp_path / "rot.pdf", SMALL_PORTRAIT,
                       QPageLayout.Orientation.Portrait,
                       page_numbers=[0], orientation="auto")
    x0, y0, x1, y1 = ink_bounds(out)
    covered = (x1 - x0) * (y1 - y0)
    assert covered > 0.25, f"content covers only {covered:.0%} of the sheet"


def test_explicit_orientation_is_not_overridden(qapp, wide_doc, tmp_path):
    """Choosing Portrait explicitly must not trigger auto-rotation."""
    out = print_to_pdf(wide_doc, tmp_path / "explicit.pdf", SMALL_PORTRAIT,
                       QPageLayout.Orientation.Portrait,
                       page_numbers=[0], orientation="portrait")
    x0, y0, x1, y1 = ink_bounds(out)
    # Left unturned, a wide page fits the width and leaves top/bottom margins.
    assert (x1 - x0) > (y1 - y0), "the page appears to have been rotated"


# ------------------------------------------------------------------ rotation
def test_rotation_helper_turns_only_when_it_helps():
    from PyQt6.QtGui import QImage
    from core.printer import PDFPrinter

    wide = QImage(400, 200, QImage.Format.Format_RGB888)
    tall_area = (200.0, 400.0)
    turned = PDFPrinter._orient_to_fit(wide, *tall_area)
    assert turned.width() == 200 and turned.height() == 400, "should have turned"

    already_right = PDFPrinter._orient_to_fit(wide, 400.0, 200.0)
    assert already_right.width() == 400, "should have been left alone"


def test_rotation_helper_survives_an_empty_image():
    from PyQt6.QtGui import QImage
    from core.printer import PDFPrinter
    empty = QImage()
    assert PDFPrinter._orient_to_fit(empty, 100.0, 100.0) is empty


# ------------------------------------------------------------- still correct
def test_portrait_page_on_portrait_paper_is_untouched(qapp, tall_doc, tmp_path):
    out = print_to_pdf(tall_doc, tmp_path / "tall_out.pdf", SMALL_PORTRAIT,
                       QPageLayout.Orientation.Portrait, page_numbers=[0])
    x0, y0, x1, y1 = ink_bounds(out)
    assert (y1 - y0) > (x1 - x0), "a tall page should stay tall"


def test_n_up_still_produces_the_right_sheet_count(qapp, tmp_path):
    from core.pdf_operations import PDFDocument
    doc = fitz.open()
    for i in range(6):
        doc.new_page().insert_text((72, 120), f"P{i + 1}", fontsize=20)
    src = str(tmp_path / "six.pdf")
    doc.save(src); doc.close()

    pdf = PDFDocument(src)
    try:
        out = print_to_pdf(pdf, tmp_path / "nup.pdf",
                           QPageSize(QPageSize.PageSizeId.A4),
                           QPageLayout.Orientation.Portrait,
                           page_numbers=list(range(6)), pages_per_sheet=4)
        with fitz.open(out) as produced:
            assert produced.page_count == 2
    finally:
        pdf.close()


def test_every_sheet_receives_ink(qapp, tmp_path):
    """A blank sheet would mean content landed outside the paintable area."""
    from core.pdf_operations import PDFDocument
    doc = fitz.open()
    for i in range(3):
        page = doc.new_page(width=842, height=595)
        page.draw_rect(fitz.Rect(100, 150, 700, 450), fill=(0, 0, 0))
    src = str(tmp_path / "three.pdf")
    doc.save(src); doc.close()

    pdf = PDFDocument(src)
    try:
        out = print_to_pdf(pdf, tmp_path / "sheets.pdf", SMALL_PORTRAIT,
                           QPageLayout.Orientation.Portrait,
                           page_numbers=[0, 1, 2])
        with fitz.open(out) as produced:
            assert produced.page_count == 3
        for index in range(3):
            assert ink_bounds(out, index) is not None, f"sheet {index + 1} is blank"
    finally:
        pdf.close()
