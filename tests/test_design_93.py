# -*- coding: utf-8 -*-
"""
The redesign of 9.3: the print window on one page, and drawing at the
screen's own resolution.

Design & development: Jaafer Sabah
"""
import pytest
from PyQt6.QtCore import QElapsedTimer, QSize
from PyQt6.QtWidgets import QScrollArea


def settle(qapp, ms=150):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


@pytest.fixture
def dialog(qapp, multipage_pdf):
    from core.pdf_operations import PDFDocument
    from ui.print_dialog import PrintDialog
    from ui.print_state import reset_print_session
    from ui.styles import get_main_stylesheet
    reset_print_session()
    before = qapp.styleSheet()
    qapp.setStyleSheet(get_main_stylesheet())       # as the program runs
    doc = PDFDocument(multipage_pdf)
    dlg = PrintDialog(doc)
    dlg.resize(1140, 800)
    dlg.show()
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 10000 and not dlg.printer_combo.count():
        qapp.processEvents()
    settle(qapp)
    # Whatever this machine's first printer remembers is not the test's.
    dlg._reset_controls_to_defaults()
    settle(qapp)
    yield dlg
    dlg._wait_for_threads()
    dlg.close()
    doc.close()
    reset_print_session()
    qapp.setStyleSheet(before)


def settings_scroll(dlg):
    return next(a for a in dlg.findChildren(QScrollArea)
                if a.widget() and a.widget().objectName() == "scrollContent")


# ================================================== the print window
def test_every_setting_is_in_view_without_scrolling(qapp, dialog):
    assert settings_scroll(dialog).verticalScrollBar().maximum() == 0


def test_every_segment_has_room_for_its_words(qapp, dialog):
    from ui.segments import Segment
    dialog.btn_both_sides.click()
    settle(qapp)
    for part in dialog.findChildren(Segment):
        if part.isVisible():
            assert part.width() >= part.sizeHint().width(), part.text()


def fill_of(widget, x=12):
    """The colour a control is filled with, beside its words."""
    return widget.grab().toImage().pixelColor(x, widget.height() // 2).name()


def test_both_sides_cannot_be_mistaken_for_one(qapp, dialog):
    """It looked like every other answer, and jobs went out the wrong way."""
    from ui.theme import get_current_theme
    teal = get_current_theme()["BOTH_SIDES"].lower()
    dialog.btn_one_side.click()
    settle(qapp)
    assert dialog.btn_print.text() == "Print one side"
    assert teal not in (fill_of(dialog.btn_print), fill_of(dialog.btn_one_side),
                        fill_of(dialog.btn_both_sides))
    dialog.btn_both_sides.click()
    settle(qapp)
    assert dialog.btn_print.text() == "Print both sides"
    assert fill_of(dialog.btn_print) == fill_of(dialog.btn_both_sides) == teal


def test_the_print_button_follows_sides_set_elsewhere(qapp, dialog):
    """By Printer Settings, remembered settings and Reset, not by a click."""
    dialog.combo_duplex.setCurrentIndex(2)
    assert dialog.btn_print.text() == "Print both sides"
    dialog._reset_controls_to_defaults()
    assert dialog.btn_print.text() == "Print one side"
    dialog.btn_both_sides.click()
    dialog._begin_printing()
    dialog._end_printing()
    assert dialog.btn_print.text() == "Print both sides"


def test_black_and_white_can_be_switched_off_again(qapp, dialog):
    """A chosen button in an exclusive group ignores setChecked(False), and
    that is how remembered settings and Reset put the color back."""
    dialog.chk_grayscale.setChecked(True)
    assert not dialog.btn_colour.isChecked()
    dialog.chk_grayscale.setChecked(False)
    assert dialog.btn_colour.isChecked()
    assert not dialog.chk_grayscale.isChecked()


def test_reset_puts_the_color_back(qapp, dialog):
    dialog.chk_grayscale.setChecked(True)
    dialog._reset_controls_to_defaults()
    assert not dialog.chk_grayscale.isChecked()
    assert dialog.btn_colour.isChecked()


def test_the_sentence_follows_copies_and_color(qapp, dialog):
    dialog.spin_copies.setValue(3)
    assert "3 copies" in dialog.lbl_job_summary.text()
    dialog.chk_grayscale.click()
    assert "grayscale" in dialog.lbl_job_summary.text()
    dialog.btn_colour.click()
    assert "grayscale" not in dialog.lbl_job_summary.text()


def test_both_sides_counts_the_paper_not_the_faces(qapp, dialog):
    pages = dialog.total_pages
    dialog.btn_both_sides.click()
    said = dialog.lbl_job_summary.text()
    assert "on %d sheet" % ((pages + 1) // 2) in said, said
    assert "both sides" in said
    assert dialog.lbl_page_count.text().startswith("Side 1")
    dialog.btn_one_side.click()
    assert "on %d sheet" % pages in dialog.lbl_job_summary.text()
    assert dialog.lbl_page_count.text().startswith("Sheet 1")


def test_the_percentage_shows_only_for_custom(qapp, dialog):
    assert not dialog.spin_scale.isVisible()
    dialog.radio_custom.click()
    assert dialog.spin_scale.isVisible() and dialog.spin_scale.isEnabled()
    dialog.radio_fit.click()
    assert not dialog.spin_scale.isVisible()


# ================================================ sharp on every screen
@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5, 2.0])
def test_an_icon_has_a_dot_for_every_dot_of_the_screen(qapp, monkeypatch, scale):
    from ui import icons
    monkeypatch.setattr(icons, "screen_scale", lambda: scale)
    icon = icons.make_icon("print", "#123456", 20)
    assert icon.availableSizes()[0] == QSize(20, 20) or scale != 1.0
    sheet = icon.pixmap(QSize(20, 20), scale)
    assert sheet.width() == round(20 * scale)
    assert round(sheet.width() / sheet.devicePixelRatio()) == 20


@pytest.fixture
def drawn(dialog, monkeypatch):
    """Every sheet handed to the label, as it was drawn.

    Asking the label for it back gives one remade for the screen it is on.
    """
    sheets = []
    real = dialog.lbl_preview.setPixmap
    monkeypatch.setattr(dialog.lbl_preview, "setPixmap",
                        lambda sheet: (sheets.append(sheet), real(sheet)))
    return sheets


def test_the_sheet_is_drawn_dot_for_dot(qapp, dialog, drawn, monkeypatch):
    dialog.update_preview()
    monkeypatch.setattr(dialog, "devicePixelRatioF", lambda: 1.5)
    dialog.update_preview()
    plain, fine = drawn
    assert fine.width() == pytest.approx(plain.width() * 1.5, abs=2)
    # The same size on screen, with more in it.
    assert fine.deviceIndependentSize().width() == pytest.approx(
        plain.deviceIndependentSize().width(), abs=2)


def test_a_sheet_shown_very_large_is_capped(qapp, dialog, drawn, monkeypatch):
    from ui.print_preview import MAX_SHEET_DOTS
    dialog._preview_fit, dialog._preview_zoom = False, 400
    dialog.update_preview()
    monkeypatch.setattr(dialog, "devicePixelRatioF", lambda: 3.0)
    dialog.update_preview()
    plain, sheet = drawn
    assert sheet.width() * sheet.height() <= MAX_SHEET_DOTS * 1.01
    # Drawn less finely, not shown smaller.
    assert sheet.deviceIndependentSize().width() == pytest.approx(
        plain.deviceIndependentSize().width(), abs=3)


# ===================================================== the main window
def test_the_chosen_place_is_lit_in_the_sidebar(qapp):
    """"transparent" on the scroll area reached the buttons inside it."""
    from PyQt6.QtGui import QColor
    from ui import styles
    from ui.sidebar import Sidebar
    rail = Sidebar()
    rail.resize(232, 800)
    rail.show()
    settle(qapp)
    button = rail._nav_buttons["home"]
    assert button.isChecked()
    seen = button.grab().toImage().pixelColor(button.width() - 20,
                                              button.height() // 2)
    assert seen == QColor(styles.get_current_theme()["SELECTED_BG"])
    rail.close()


def test_recent_files_are_not_cut_off_when_the_window_narrows(qapp, tmp_path,
                                                              multipage_pdf):
    from ui.home_view import HomeView
    view = HomeView()
    view.resize(1300, 850)
    view.show()
    settle(qapp)
    view.set_recent_files([str(tmp_path / ("%d.pdf" % i)) for i in range(10)])
    settle(qapp)
    view.resize(900, 850)
    settle(qapp, 300)
    host = view.recent_host
    shown = [c for c in view._recent_cards if c.isVisible()]
    assert shown
    assert max(c.geometry().right() for c in shown) < host.width()
    # Two full rows, whatever the width.
    assert len({c.y() for c in shown}) == 2
    # The cards follow the window; they do not hold it open.
    assert host.minimumWidth() <= 1
    view.close()

