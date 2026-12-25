# -*- coding: utf-8 -*-
"""
Reverse pages, the preview against the paper, and a crash in the preview.
Each measured first (7 pages unless said):

  * Reverse pages reversed the pages, not the sheets. Printed on both
    sides that put page 6 on the back of page 7 and left page 1 alone at the
    end; with two to a sheet it put 7 and 6 on the first sheet, 6 on the
    right; turned over by hand it paired every page wrongly. Only one page to
    a side of a sheet came out right.
  * The red 1 went on the first sheet sent -- the last page, with Reverse on.
  * The preview disagreed with the paper: Actual size and Shrink showed the
    page at 72% of the sheet where the paper had 96%, Custom 50% at 36%,
    Landscape showed an upright page turned and filling the sheet where the
    paper had it upright in the middle, and four to a sheet down-then-across
    swapped pages 2 and 3.
  * Any error while the preview was drawn ended the program: the painter
    was left running on the sheet, and Qt aborts when such a sheet is let go.

Design & development: Jaafer Sabah
"""
import os
import subprocess
import sys
import textwrap

import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer, QMarginsF, QSizeF
from PyQt6.QtGui import QPageLayout, QPageSize
from PyQt6.QtPrintSupport import QPrinter

from core import duplex

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLORS = [(1, 0, 0), (0, 0.7, 0), (0, 0, 1), (1, 0.6, 0)]


def settle(qapp, rounds=60):
    for _ in range(rounds):
        qapp.processEvents()


# ============================================================ the sheets
def test_last_sheet_first_keeps_each_sheet_whole():
    assert duplex.last_sheet_first([0, 1, 2, 3, 4, 5, 6]) == [6, 5, 4, 3, 2, 1, 0]
    assert duplex.last_sheet_first([0, 1, 2, 3, 4, 5, 6], 2) == \
        [6, None, 4, 5, 2, 3, 0, 1]
    assert duplex.last_sheet_first([0, 1, 2, 3], 2) == [2, 3, 0, 1]
    assert duplex.last_sheet_first([], 2) == []


@pytest.fixture
def dialog(qapp, tmp_path):
    import ui.print_dialog as pd
    from core.pdf_operations import PDFDocument
    path = str(tmp_path / "seven.pdf")
    doc = fitz.open()
    for i in range(7):
        page = doc.new_page(width=595, height=842)
        page.draw_rect(page.rect, color=COLORS[i % 4], fill=COLORS[i % 4])
    doc.save(path)
    doc.close()
    pd.reset_print_session()
    pdf = PDFDocument(path)
    dlg = pd.PrintDialog(pdf)
    dlg.resize(1300, 900)
    dlg.show()
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 6000 and dlg.printer_combo.count() == 0:
        qapp.processEvents()
    settle(qapp, 100)
    if not dlg.printer_combo.count():
        dlg.close()
        pytest.skip("no printers installed")
    yield dlg
    dlg._wait_for_threads()
    dlg.close()
    pdf.close()
    pd.reset_print_session()


def paper(sequence, per_sheet, two_sided):
    """What a printer makes of what it is sent: sheets of (front, back)."""
    sides = [[p + 1 for p in sequence[i:i + per_sheet] if p is not None]
             for i in range(0, len(sequence), per_sheet)]
    if not two_sided:
        return [(side, []) for side in sides]
    return [(sides[i], sides[i + 1] if i + 1 < len(sides) else [])
            for i in range(0, len(sides), 2)]


def set_job(dlg, per_sheet, two_sided, reverse):
    dlg.btn_multi_tab.setChecked(per_sheet > 1)
    dlg.btn_size_tab.setChecked(per_sheet == 1)
    dlg._toggle_tabs()
    if per_sheet > 1:
        dlg.combo_pps.setCurrentText(str(per_sheet))
    dlg._printer_can_duplex = True
    dlg.combo_duplex.setCurrentIndex(1 if two_sided else 0)
    dlg.chk_reverse.setChecked(reverse)
    dlg._update_pages()
    return list(dlg.pages_to_print)


@pytest.mark.parametrize("per_sheet,two_sided", [(1, False), (1, True),
                                                 (2, False), (2, True)])
def test_reverse_gives_the_same_sheets_last_first(dialog, per_sheet, two_sided):
    normal = paper(set_job(dialog, per_sheet, two_sided, False), per_sheet, two_sided)
    reverse = paper(set_job(dialog, per_sheet, two_sided, True), per_sheet, two_sided)
    assert reverse == list(reversed(normal)), \
        "reversed: %s, normal: %s" % (reverse, normal)


def test_the_summary_counts_pages_not_blanks(dialog):
    set_job(dialog, 1, True, True)
    assert None in dialog.pages_to_print
    assert dialog.lbl_job_summary.text().startswith("7 pages")
    set_job(dialog, 1, False, False)


def test_changing_the_sides_reorders_a_reversed_job(dialog):
    set_job(dialog, 1, False, True)
    one_side = list(dialog.pages_to_print)
    dialog.btn_both_sides.setChecked(True)
    assert dialog.pages_to_print != one_side
    assert paper(dialog.pages_to_print, 1, True)[0] == ([7], [])


# --------------------------------------------------------- by hand
@pytest.mark.parametrize("pages,per_sheet", [(7, 1), (8, 1), (7, 2), (9, 2)])
@pytest.mark.parametrize("stack_reversed", [False, True])
@pytest.mark.parametrize("feed_reversed", [True, False])
def test_by_hand_every_back_on_its_own_sheet(dialog, monkeypatch, pages,
                                             per_sheet, stack_reversed,
                                             feed_reversed):
    """Both passes as sent, then the stack as the paper goes round."""
    import ui.turn_paper_dialog as tp
    monkeypatch.setattr(tp.TurnPaperDialog, "exec", lambda self: 1)
    monkeypatch.setattr(tp.TurnPaperDialog, "reverse",
                        property(lambda self: feed_reversed), raising=False)
    set_job(dialog, per_sheet, False, stack_reversed)
    dialog.chosen_pages = list(range(pages))
    sent = []
    try:
        dialog._print_both_sides_by_hand(
            lambda seq, mark: sent.append(list(seq)) or True, "Any", per_sheet)
    finally:
        dialog._end_printing()      # as _print_document does after it
    first, second = sent
    # the first pass, sheet by sheet, as it comes out
    printed = [[p for p in first[i:i + per_sheet] if p is not None]
               for i in range(0, len(first), per_sheet)]
    fed = list(reversed(printed)) if feed_reversed else printed
    runs = [second[i:i + per_sheet] for i in range(0, len(second), per_sheet)]
    result = {tuple(front): [p for p in run if p is not None]
              for front, run in zip(fed, runs)}
    sheets = duplex.sheets_of(list(range(pages)), per_sheet)
    meant = {tuple(sheets[i]): (sheets[i + 1] if i + 1 < len(sheets) else [])
             for i in range(0, len(sheets), 2)}
    for front, back in meant.items():
        assert result.get(front, []) == back, \
            "front %s got back %s" % (front, result.get(front))


# ============================================================== the mark
def test_the_mark_is_on_the_sheet_with_the_first_page(qapp, tmp_path):
    from core.pdf_operations import PDFDocument
    from core.printer import PDFPrinter, mark_sheet_for
    assert mark_sheet_for([[6], [5], [0]]) == 2
    assert mark_sheet_for([[0, 1], [2]]) == 0
    assert mark_sheet_for([[None]]) is None
    source = str(tmp_path / "white.pdf")
    blank = fitz.open()
    for _ in range(3):
        blank.new_page()
    blank.save(source)
    blank.close()
    doc = PDFDocument(source)
    out = str(tmp_path / "marked.pdf")
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(out)
    try:
        PDFPrinter(doc).print_document(
            printer=printer, page_numbers=[2, 1, 0], mark_first_sheet=True)
    finally:
        doc.close()
    marked = []
    with fitz.open(out) as f:
        for page in f:
            pix = page.get_pixmap(dpi=60)
            marked.append(any(
                pix.pixel(x, y)[0] > 150 and pix.pixel(x, y)[1] < 110
                for y in range(pix.height // 6) for x in range(pix.width)))
    # sheets hold pages 3, 2, 1: the red 1 belongs on the last
    assert marked == [False, False, True], marked


# =================================================== preview and paper
def ink_boxes(width, height, pixel):
    found = {}
    for y in range(0, height, 2):
        for x in range(0, width, 2):
            r, g, b = pixel(x, y)
            for k, (cr, cg, cb) in enumerate(COLORS):
                if abs(r - cr * 255) < 40 and abs(g - cg * 255) < 40 and abs(b - cb * 255) < 40:
                    box = found.setdefault(k, [x, y, x, y])
                    box[0] = min(box[0], x)
                    box[1] = min(box[1], y)
                    box[2] = max(box[2], x)
                    box[3] = max(box[3], y)
    return {k: (b[0] / width, b[1] / height, b[2] / width, b[3] / height)
            for k, b in found.items()}


def compare(qapp, dlg, tmp_path, scale_mode="fit", orientation="auto",
            per_sheet=1, direction="horizontal"):
    from core.printer import PDFPrinter
    dlg.chk_reverse.setChecked(False)
    dlg.combo_duplex.setCurrentIndex(0)
    dlg.btn_size_tab.setChecked(per_sheet == 1)
    dlg.btn_multi_tab.setChecked(per_sheet > 1)
    dlg._toggle_tabs()
    if per_sheet > 1:
        dlg.combo_pps.setCurrentText(str(per_sheet))
        dlg.combo_direction.setCurrentText(direction.capitalize())
    {"fit": dlg.radio_fit, "actual": dlg.radio_actual, "shrink": dlg.radio_shrink,
     "custom": dlg.radio_custom}[scale_mode].setChecked(True)
    {"auto": dlg.radio_auto_orient, "portrait": dlg.radio_portrait,
     "landscape": dlg.radio_landscape}[orientation].setChecked(True)
    dlg._update_pages()
    dlg.update_preview()
    settle(qapp, 5)
    image = dlg.lbl_preview.pixmap().toImage()
    shown = ink_boxes(image.width(), image.height(),
                      lambda x, y: image.pixelColor(x, y).getRgb()[:3])
    shown_wide = image.width() > image.height()

    out = str(tmp_path / "paper.pdf")
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(out)
    layout = printer.pageLayout()
    layout.setPageSize(QPageSize(QSizeF(*dlg._current_paper_inches()),
                                 QPageSize.Unit.Inch))
    layout.setUnits(QPageLayout.Unit.Point)
    layout.setMargins(QMarginsF(0, 0, 0, 0))
    printer.setPageLayout(layout)
    PDFPrinter(dlg.pdf_doc).print_document(
        printer=printer, page_numbers=dlg.pages_to_print, scale_mode=scale_mode,
        custom_scale=dlg.spin_scale.value(), orientation=orientation,
        pages_per_sheet=per_sheet, layout_direction=direction)
    with fitz.open(out) as f:
        pix = f[0].get_pixmap(dpi=30)
        printed = ink_boxes(pix.width, pix.height, lambda x, y: pix.pixel(x, y)[:3])
        printed_wide = f[0].rect.width > f[0].rect.height
    assert shown_wide == printed_wide, "the sheet is turned differently"
    assert shown.keys() == printed.keys(), (shown, printed)
    for k in shown:
        worst = max(abs(a - b) for a, b in zip(shown[k], printed[k]))
        assert worst < 0.04, "page %d: preview %s, paper %s" % (k + 1, shown[k], printed[k])


@pytest.mark.parametrize("scale_mode", ["fit", "actual", "shrink"])
def test_the_preview_shows_the_size_that_prints(qapp, dialog, tmp_path, scale_mode):
    compare(qapp, dialog, tmp_path, scale_mode)


def test_the_preview_shows_a_custom_scale_truly(qapp, dialog, tmp_path):
    dialog.spin_scale.setValue(50)
    compare(qapp, dialog, tmp_path, "custom")


def test_the_preview_shows_landscape_as_it_prints(qapp, dialog, tmp_path):
    compare(qapp, dialog, tmp_path, "fit", "landscape")


@pytest.mark.parametrize("direction", ["horizontal", "vertical"])
def test_the_preview_puts_the_pages_where_they_print(qapp, dialog, tmp_path,
                                                    direction):
    compare(qapp, dialog, tmp_path, per_sheet=4, direction=direction)


# ============================================== a preview that failed
def test_a_preview_that_fails_says_so_and_the_program_lives(tmp_path):
    """Run in a process of its own: before, this ended the process."""
    script = tmp_path / "fail.py"
    script.write_text(textwrap.dedent("""
        import os, sys, tempfile
        os.environ["PDFMANAGER_SANDBOX"] = tempfile.mkdtemp()
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        sys.path.insert(0, %r)
        import fitz
        from PyQt6.QtWidgets import QApplication
        app = QApplication([])
        import ui.print_dialog as pd
        from core.pdf_operations import PDFDocument
        path = os.path.join(tempfile.mkdtemp(), "a.pdf")
        d = fitz.open(); d.new_page(); d.save(path); d.close()
        doc = PDFDocument(path)
        dlg = pd.PrintDialog(doc)
        def broken(*a, **k):
            raise RuntimeError("this page cannot be drawn")
        fitz.Page.get_pixmap = broken
        dlg._ui_ready = True
        dlg.pages_to_print = [0]
        dlg.update_preview()
        import gc; gc.collect()
        for _ in range(20): app.processEvents()
        print("ALIVE", dlg.lbl_preview.text().splitlines()[0])
    """ % ROOT))
    result = subprocess.run([sys.executable, str(script)], capture_output=True,
                            text=True, timeout=120)
    assert "ALIVE Preview Error:" in result.stdout, \
        "exit %s: %s" % (result.returncode, result.stderr[-800:])
