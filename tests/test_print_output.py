# -*- coding: utf-8 -*-
"""
What actually lands on the paper.

A document came out of the printer shrunk into one corner of an A4 sheet, on
every printer tried. The cause was the Multiple setting: nine pages to a sheet
puts a whole document in a ninth of the page, and it stayed switched on for
every job that followed.

These tests print to a PDF and measure the ink, because that is the only way to
tell the difference between "the code ran" and "the page came out right".

Design & development: Jaafer Sabah
"""
import os

import fitz
import pytest
from PyQt6.QtCore import QMarginsF
from PyQt6.QtGui import QPageLayout, QPageSize
from PyQt6.QtPrintSupport import QPrinter

from core.pdf_operations import PDFDocument
from core.printer import PDFPrinter


@pytest.fixture
def a4_form(tmp_path):
    """An A4 page with a ruled box over most of it, like a printed form."""
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.draw_rect(fitz.Rect(50, 50, 545, 792), color=(0, 0, 0), width=1.5)
    for i in range(12):
        y = 90 + i * 55
        page.draw_line(fitz.Point(60, y), fitz.Point(535, y),
                       color=(0, 0, 0), width=0.8)
    path = str(tmp_path / "form.pdf")
    doc.save(path)
    doc.close()
    return path


def print_to_pdf(source, out_path, **kwargs):
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(out_path)
    layout = printer.pageLayout()
    layout.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    layout.setUnits(QPageLayout.Unit.Point)
    layout.setMargins(QMarginsF(0, 0, 0, 0))
    printer.setPageLayout(layout)

    doc = PDFDocument(source)
    try:
        return PDFPrinter(doc).print_document(
            printer=printer, page_numbers=[0], **kwargs)
    finally:
        doc.close()


def ink_box(path, page=0):
    """Where the ink sits on the sheet, as percentages of it."""
    out = fitz.open(path)
    pix = out[page].get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
    width, height, channels, data = pix.width, pix.height, pix.n, pix.samples
    left, top, right, bottom = width, height, -1, -1
    for y in range(0, height, 2):
        row = y * pix.stride
        for x in range(0, width, 2):
            if data[row + x * channels] < 200:
                left = min(left, x)
                right = max(right, x)
                top = min(top, y)
                bottom = max(bottom, y)
    out.close()
    if right < 0:
        return None
    return {"left": left / width * 100, "top": top / height * 100,
            "width": (right - left) / width * 100,
            "height": (bottom - top) / height * 100}


# ============================================ the page must fill the sheet
def test_an_a4_page_fills_an_a4_sheet(qapp, a4_form, tmp_path):
    """The reported fault: the form printed into a corner of the paper."""
    out = str(tmp_path / "out.pdf")
    assert print_to_pdf(a4_form, out, scale_mode="fit", orientation="auto")

    box = ink_box(out)
    assert box is not None, "nothing was printed"
    assert box["width"] > 75, \
        "the page covers only %.0f%% of the sheet's width" % box["width"]
    assert box["height"] > 80, \
        "the page covers only %.0f%% of the sheet's height" % box["height"]


def test_the_page_is_not_pushed_into_a_corner(qapp, a4_form, tmp_path):
    out = str(tmp_path / "out.pdf")
    print_to_pdf(a4_form, out, scale_mode="fit", orientation="auto")
    box = ink_box(out)
    # Centred means the margin on the left matches the one on the right.
    right_margin = 100 - box["left"] - box["width"]
    assert abs(box["left"] - right_margin) < 4, \
        "the page sits %.0f%% from the left and %.0f%% from the right" % (
            box["left"], right_margin)


@pytest.mark.parametrize("scale_mode", ["fit", "shrink", "actual"])
def test_every_scale_mode_still_fills_the_sheet(qapp, a4_form, tmp_path,
                                                scale_mode):
    """A4 onto A4 should come out the same size whichever of these is chosen."""
    out = str(tmp_path / ("out_%s.pdf" % scale_mode))
    print_to_pdf(a4_form, out, scale_mode=scale_mode, orientation="auto")
    box = ink_box(out)
    assert box["width"] > 75, "%s printed at %.0f%% width" % (
        scale_mode, box["width"])


# ================================== multiple pages a sheet, when asked for
@pytest.mark.parametrize("per_sheet,expected", [(1, 75), (2, 35), (4, 35),
                                                (9, 22), (16, 16)])
def test_n_up_shrinks_the_page_as_it_should(qapp, a4_form, tmp_path,
                                            per_sheet, expected):
    """Asked for, this is right; the fault was that it was never asked for."""
    out = str(tmp_path / ("nup_%d.pdf" % per_sheet))
    print_to_pdf(a4_form, out, scale_mode="fit", orientation="auto",
                 pages_per_sheet=per_sheet, layout_direction="horizontal")
    box = ink_box(out)
    assert box["width"] > expected * 0.7
    if per_sheet > 1:
        assert box["width"] < 60, \
            "%d-up drew the page at %.0f%% width" % (per_sheet, box["width"])


def test_nine_up_is_what_the_reported_photo_showed(qapp, a4_form, tmp_path):
    """The measurement that identified the cause, kept as a test."""
    out = str(tmp_path / "nine.pdf")
    print_to_pdf(a4_form, out, scale_mode="fit", orientation="auto",
                 pages_per_sheet=9, layout_direction="horizontal")
    box = ink_box(out)
    assert box["left"] < 8 and box["top"] < 8, "not in the top-left corner"
    assert 20 < box["width"] < 36
    assert 20 < box["height"] < 36


# ============================== the setting must not survive into the next job
def open_dialog(qapp, path):
    from PyQt6.QtCore import QElapsedTimer
    from ui.print_dialog import PrintDialog
    doc = PDFDocument(path)
    dialog = PrintDialog(doc)
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 5000 and dialog.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(60):
        qapp.processEvents()
    return doc, dialog


def test_multiple_does_not_follow_the_next_file(qapp, a4_form):
    doc, first = open_dialog(qapp, a4_form)
    if not first.printer_combo.count():
        pytest.skip("no printers installed")
    try:
        assert first.btn_size_tab.isChecked(), "a print window opened on Multiple"
        first.btn_multi_tab.setChecked(True)
        first._toggle_tabs()
        first.combo_pps.setCurrentText("9")
        first.chk_grayscale.setChecked(True)
        first._save_session_settings()
    finally:
        first._wait_for_threads()
        first.close()
        doc.close()

    doc, second = open_dialog(qapp, a4_form)
    try:
        assert second.btn_multi_tab.isChecked() is False, \
            "nine pages a sheet carried over into the next job"
        assert second.btn_size_tab.isChecked() is True
        # what should still be remembered, is
        assert second.combo_pps.currentText() == "9"
        assert second.chk_grayscale.isChecked() is True
    finally:
        second._wait_for_threads()
        second.close()
        doc.close()


def test_a_fresh_window_prints_one_page_a_sheet(qapp, a4_form):
    doc, dialog = open_dialog(qapp, a4_form)
    if not dialog.printer_combo.count():
        pytest.skip("no printers installed")
    try:
        pages_per_sheet = 1
        if dialog.btn_multi_tab.isChecked():
            pages_per_sheet = int(dialog.combo_pps.currentText())
        assert pages_per_sheet == 1
    finally:
        dialog._wait_for_threads()
        dialog.close()
        doc.close()


# ==================================== saying out loud what is about to happen
# The nine-up job came back a second time. Nothing on screen and nothing in any
# log said what had been sent, so working out why meant measuring a photograph
# of the paper. Both of those gaps are closed here.

@pytest.fixture
def clean_print_session():
    """Print settings persist for the process, so state them, do not inherit."""
    from ui.print_state import reset_print_session
    reset_print_session()
    yield
    reset_print_session()


def test_the_summary_describes_an_ordinary_job(qapp, a4_form,
                                               clean_print_session):
    doc, dialog = open_dialog(qapp, a4_form)
    try:
        assert dialog.lbl_job_summary.text() == "1 page on 1 sheet"
        assert dialog.lbl_job_summary.property("warn") == "no"
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()


def test_the_summary_counts_copies_and_colour(qapp, a4_form, clean_print_session):
    doc, dialog = open_dialog(qapp, a4_form)
    try:
        dialog.spin_copies.setValue(4)
        dialog.chk_grayscale.setChecked(True)
        dialog.chk_reverse.setChecked(True)
        dialog._update_pages()
        text = dialog.lbl_job_summary.text()
        assert "4 copies" in text
        assert "grayscale" in text
        assert "reversed" in text
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()


def test_the_summary_shouts_about_pages_to_a_sheet(qapp, a4_form, clean_print_session):
    """This is the setting that ruined two jobs, so it gets the colour."""
    doc, dialog = open_dialog(qapp, a4_form)
    try:
        dialog.btn_multi_tab.setChecked(True)
        dialog._toggle_tabs()
        dialog.combo_pps.setCurrentText("9")
        dialog._update_pages()
        assert "9 to a sheet" in dialog.lbl_job_summary.text()
        assert dialog.lbl_job_summary.property("warn") == "yes"
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()


def test_the_summary_goes_quiet_again(qapp, a4_form, clean_print_session):
    doc, dialog = open_dialog(qapp, a4_form)
    try:
        dialog.btn_multi_tab.setChecked(True)
        dialog._toggle_tabs()
        dialog._update_pages()
        assert dialog.lbl_job_summary.property("warn") == "yes"
        dialog.btn_size_tab.setChecked(True)
        dialog._toggle_tabs()
        dialog._update_pages()
        assert dialog.lbl_job_summary.property("warn") == "no"
        assert "to a sheet" not in dialog.lbl_job_summary.text()
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()


def test_every_job_is_written_down(qapp, a4_form, tmp_path, monkeypatch):
    """The log must name the setting that decides how large the page lands."""
    monkeypatch.setenv("PDFMANAGER_SANDBOX", str(tmp_path))
    from core import crash_guard

    doc, dialog = open_dialog(qapp, a4_form)
    try:
        dialog.spin_copies.setValue(2)
        dialog._record_job("fit", "auto", 9, False)
        text = open(crash_guard.log_path(), encoding="utf-8").read()
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()

    assert "print job" in text
    assert "PAGES/SHEET : 9" in text
    assert "this is what shrinks the page" in text
    assert "copies      : 2" in text


def test_an_ordinary_job_is_written_down_without_the_warning(qapp, a4_form,
                                                            tmp_path,
                                                            monkeypatch):
    monkeypatch.setenv("PDFMANAGER_SANDBOX", str(tmp_path))
    from core import crash_guard

    doc, dialog = open_dialog(qapp, a4_form)
    try:
        dialog._record_job("fit", "auto", 1, False)
        text = open(crash_guard.log_path(), encoding="utf-8").read()
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()

    assert "PAGES/SHEET : 1" in text
    assert "this is what shrinks the page" not in text


# ================================ how finely a page is drawn, and how long it takes
# Printing at the device's own resolution was what stopped the page coming out
# in a corner. Rasterising every page at that resolution as well was a
# different matter: a 23-page job took 13 seconds with the window frozen, and
# on a 1200 dpi printer it would have taken nearly a minute. The picture is now
# capped at 300 dpi, which is what a printed page is judged at. The printer is
# not capped, because that is the part that decides the size on paper.

def test_a_fine_printer_is_not_drawn_at_its_own_resolution():
    from core.printer import RENDER_DPI_CAP, PDFPrinter
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setResolution(1200)
    assert PDFPrinter.render_dpi_for(printer) == RENDER_DPI_CAP


def test_a_coarse_printer_is_not_drawn_finer_than_it_is():
    """The cap is a ceiling, not a target."""
    from core.printer import PDFPrinter
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setResolution(150)
    assert PDFPrinter.render_dpi_for(printer) == 150


def test_the_printer_keeps_its_own_resolution(qapp, a4_form, tmp_path):
    """Capping the picture must not cap the page. That is the corner bug."""
    from core.printer import PDFPrinter
    out = str(tmp_path / "kept.pdf")
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(out)
    printer.setResolution(600)

    doc = PDFDocument(a4_form)
    try:
        PDFPrinter(doc).print_document(printer=printer, page_numbers=[0],
                                       scale_mode="fit", orientation="auto")
    finally:
        doc.close()
    assert printer.resolution() == 600


def test_the_page_still_fills_the_sheet_at_the_capped_size(qapp, a4_form,
                                                          tmp_path):
    """The measurement that matters: less work, same page."""
    out = str(tmp_path / "capped.pdf")
    assert print_to_pdf(a4_form, out, scale_mode="fit", orientation="auto")
    box = ink_box(out)
    assert box["width"] > 75, "the page covers %.0f%% of the width" % box["width"]
    assert box["height"] > 80


def test_a_long_job_says_which_sheet_it_is_on(qapp, tmp_path):
    """Several seconds of drawing with no repaint reads as a hang."""
    import fitz
    from core.printer import PDFPrinter

    source = str(tmp_path / "many.pdf")
    doc = fitz.open()
    for _ in range(5):
        doc.new_page(width=595, height=842)
    doc.save(source)
    doc.close()

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(tmp_path / "many_out.pdf"))

    seen = []
    pdf = PDFDocument(source)
    try:
        PDFPrinter(pdf).print_document(
            printer=printer, page_numbers=list(range(5)),
            scale_mode="fit", orientation="auto",
            on_sheet=lambda n, total: seen.append((n, total)))
    finally:
        pdf.close()

    assert seen == [(1, 5), (2, 5), (3, 5), (4, 5), (5, 5)]


def test_a_reporter_that_throws_does_not_stop_the_job(qapp, a4_form, tmp_path):
    """Telling the user how it is going must never be why the job fails."""
    from core.printer import PDFPrinter

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(tmp_path / "noisy.pdf"))

    def explode(number, total):
        raise RuntimeError("the button fell off")

    doc = PDFDocument(a4_form)
    try:
        assert PDFPrinter(doc).print_document(
            printer=printer, page_numbers=[0], scale_mode="fit",
            orientation="auto", on_sheet=explode)
    finally:
        doc.close()


def measure_at(source, out_path, resolution, scale_mode):
    """Print at a given device resolution and report where the ink sits."""
    from core.printer import PDFPrinter
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(out_path)
    printer.setResolution(resolution)
    layout = printer.pageLayout()
    layout.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    layout.setUnits(QPageLayout.Unit.Point)
    layout.setMargins(QMarginsF(0, 0, 0, 0))
    printer.setPageLayout(layout)

    doc = PDFDocument(source)
    try:
        PDFPrinter(doc).print_document(printer=printer, page_numbers=[0],
                                       scale_mode=scale_mode,
                                       orientation="auto")
    finally:
        doc.close()
    return ink_box(out_path)


@pytest.mark.parametrize("scale_mode", ["actual", "shrink", "custom"])
def test_the_size_on_paper_does_not_follow_the_raster(qapp, a4_form, tmp_path,
                                                      scale_mode):
    """Below the cap and above it, the page must come out the same size.

    Actual and Shrink meant "one image pixel per device dot", which was a true
    physical size only while the page was rasterised at the device's own
    resolution. Capping the raster made both of them print at half size, and
    this is the measurement that caught it.
    """
    below = measure_at(a4_form, str(tmp_path / ("%s_150.pdf" % scale_mode)),
                       150, scale_mode)
    above = measure_at(a4_form, str(tmp_path / ("%s_600.pdf" % scale_mode)),
                       600, scale_mode)
    assert abs(below["width"] - above["width"]) < 3, (
        "%s printed at %.0f%% width on a 150 dpi device and %.0f%% on a 600 "
        "dpi one" % (scale_mode, below["width"], above["width"]))
    assert abs(below["height"] - above["height"]) < 3


def test_the_button_counts_the_sheets(qapp, a4_form, clean_print_session):
    doc, dialog = open_dialog(qapp, a4_form)
    try:
        dialog._printing_sheet(3, 23)
        assert dialog.btn_print.text() == "Printing 3 / 23"
        # A single-sheet job says nothing; there is nothing to count.
        dialog.btn_print.setText("Printing...")
        dialog._printing_sheet(1, 1)
        assert dialog.btn_print.text() == "Printing..."
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()
