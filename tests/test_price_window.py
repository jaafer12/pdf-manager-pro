# -*- coding: utf-8 -*-
"""
The header price button, and the Job price window it opens.

Two chips used to sit in the header: one counting pages, one showing the price,
with two rate switches beside them. They are now a single button, and the
switches live in a small window of their own.

Design & development: Jaafer Sabah
"""
import os

import pytest

from core import pricing


@pytest.fixture(autouse=True)
def known_modes(request):
    """QSettings outlives the process, so state the rates rather than inherit."""
    if "fresh_window" not in request.fixturenames:
        yield
        return
    window = request.getfixturevalue("fresh_window")
    window.set_price_mode(pricing.MODE_BW)
    window.set_sides_mode(pricing.SIDES_DOUBLE)
    yield
    if window.price_dialog is not None:
        window.price_dialog.close()
    window.set_price_mode(pricing.MODE_BW)
    window.set_sides_mode(pricing.SIDES_DOUBLE)


def open_doc(qapp, window, path, new_tab=False):
    if new_tab:
        window._add_new_tab()
    window.open_file(path)
    for _ in range(120):
        qapp.processEvents()
    return window


# ============================================================== the one button
def test_the_old_chips_are_gone(qapp, fresh_window):
    """A leftover chip would mean two places showing the same number."""
    assert not hasattr(fresh_window, "total_counter")
    assert not hasattr(fresh_window, "price_toggle")
    assert not hasattr(fresh_window, "sides_toggle")


def test_the_button_is_hidden_with_nothing_open(qapp, fresh_window):
    assert fresh_window.price_button.isVisible() is False


def test_the_button_shows_files_pages_and_price(qapp, fresh_window,
                                                multipage_pdf, sample_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    open_doc(qapp, window, sample_pdf, new_tab=True)

    assert window.price_button_pages.text() == "2 files · 6 pages"
    assert window.price_button_amount.text() == "150 IQD"


def test_the_button_says_one_file_one_page(qapp, fresh_window, sample_pdf):
    window = open_doc(qapp, fresh_window, sample_pdf)
    assert window.price_button_pages.text() == "1 file · 1 page"


def test_the_button_always_matches_the_computed_price(qapp, fresh_window,
                                                      multipage_pdf):
    """Whatever the rates, the button shows the number job_price returns."""
    window = open_doc(qapp, fresh_window, multipage_pdf)
    for mode in pricing.MODES:
        for sides in pricing.SIDES:
            window.set_price_mode(mode)
            window.set_sides_mode(sides)
            qapp.processEvents()
            assert window.price_button_amount.text() ==                 pricing.format_money(window.job_price())


def test_the_button_follows_the_documents(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    before = window.price_button_amount.text()
    window.delete_pages([0])
    for _ in range(120):
        qapp.processEvents()
    assert window.price_button_amount.text() != before
    assert window.price_button_pages.text().endswith("4 pages")


def test_the_tooltip_lists_the_files_and_the_rate(qapp, fresh_window,
                                                  multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    tip = window.price_button.toolTip()
    assert os.path.basename(multipage_pdf) in tip
    assert "B/W" in tip and "2-Sided" in tip
    assert "Click for the price window" in tip


# ================================================================== the window
def test_clicking_opens_the_window(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window.price_button.clicked.emit()
    qapp.processEvents()
    assert window.price_dialog is not None
    assert window.price_dialog.isVisible()


def test_the_window_does_not_block_the_program(qapp, fresh_window,
                                               multipage_pdf):
    """It must stay open while work carries on."""
    window = open_doc(qapp, fresh_window, multipage_pdf)
    dialog = window.show_price_dialog()
    assert dialog.isModal() is False


def test_opening_twice_reuses_the_same_window(qapp, fresh_window,
                                              multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    first = window.show_price_dialog()
    second = window.show_price_dialog()
    assert first is second


def test_closing_it_lets_it_be_opened_again(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    dialog = window.show_price_dialog()
    dialog.close()
    qapp.processEvents()
    assert window.price_dialog is None
    assert window.show_price_dialog() is not None


def test_the_file_names_are_in_the_tooltip(qapp, fresh_window,
                                           multipage_pdf, sample_pdf):
    """They are off the face of the window so its height never grows."""
    window = open_doc(qapp, fresh_window, multipage_pdf)
    open_doc(qapp, window, sample_pdf, new_tab=True)
    dialog = window.show_price_dialog()
    qapp.processEvents()

    tip = dialog.row_files.toolTip()
    assert os.path.basename(multipage_pdf) in tip
    assert os.path.basename(sample_pdf) in tip
    assert "5 pages" in tip and "1 page" in tip


def test_the_counts_are_on_the_face(qapp, fresh_window,
                                    multipage_pdf, sample_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    open_doc(qapp, window, sample_pdf, new_tab=True)
    dialog = window.show_price_dialog()
    assert dialog.lbl_files.text() == "2"
    assert dialog.lbl_pages.text() == "6"


def test_the_price_is_the_loudest_thing_in_the_window(qapp, fresh_window,
                                                      multipage_pdf):
    """The whole design rests on the figure being readable at a distance."""
    window = open_doc(qapp, fresh_window, multipage_pdf)
    dialog = window.show_price_dialog()
    qapp.processEvents()

    amount = dialog.lbl_amount.font().pointSizeF()
    if amount <= 0:
        amount = dialog.lbl_amount.font().pixelSize()
    for smaller in (dialog.lbl_files, dialog.lbl_pages, dialog.lbl_formula,
                    dialog.lbl_rate, dialog.btn_close):
        other = smaller.font().pointSizeF()
        if other <= 0:
            other = smaller.font().pixelSize()
        assert amount > other * 1.8, "%r is nearly as large as the price" % (
            smaller.objectName() or smaller)


def test_the_window_shows_the_sum_behind_the_price(qapp, fresh_window,
                                                   multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    dialog = window.show_price_dialog()
    assert dialog.amount_text() == "125 IQD"
    assert dialog.lbl_amount.text() == "125"
    assert dialog.lbl_currency.text() == "IQD"
    assert dialog.lbl_formula.text() == "5 ÷ 2 × 50"


def test_the_window_names_the_bulk_rate(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window.set_price_mode(pricing.MODE_COLOR)
    dialog = window.show_price_dialog()
    assert "bulk rate" in dialog.lbl_rate.text().lower()


def test_the_window_explains_one_sided(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window.set_sides_mode(pricing.SIDES_SINGLE)
    dialog = window.show_price_dialog()
    assert "× 2" in dialog.lbl_formula.text()
    assert "one side only" in dialog.lbl_rate.text().lower()


def test_the_switches_change_the_price(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    dialog = window.show_price_dialog()

    dialog.mode_buttons[pricing.MODE_COLOR].click()
    qapp.processEvents()
    assert window.price_mode == pricing.MODE_COLOR
    assert dialog.amount_text() == pricing.format_money(
        pricing.price_for(5, pricing.MODE_COLOR, pricing.SIDES_DOUBLE))

    dialog.sides_buttons[pricing.SIDES_SINGLE].click()
    qapp.processEvents()
    assert window.sides_mode == pricing.SIDES_SINGLE


def test_the_switches_are_exclusive(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    dialog = window.show_price_dialog()
    dialog.mode_buttons[pricing.MODE_COLOR].click()
    qapp.processEvents()
    assert dialog.mode_buttons[pricing.MODE_COLOR].isChecked()
    assert not dialog.mode_buttons[pricing.MODE_BW].isChecked()


def test_the_header_button_follows_the_window(qapp, fresh_window,
                                              multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    dialog = window.show_price_dialog()
    dialog.sides_buttons[pricing.SIDES_SINGLE].click()
    qapp.processEvents()
    assert window.price_button_amount.text() == dialog.amount_text()


def test_the_window_follows_the_documents(qapp, fresh_window,
                                          multipage_pdf, sample_pdf):
    """It stays open while files are opened, and must not go stale."""
    window = open_doc(qapp, fresh_window, multipage_pdf)
    dialog = window.show_price_dialog()
    before = dialog.amount_text()

    open_doc(qapp, window, sample_pdf, new_tab=True)
    qapp.processEvents()

    assert dialog.amount_text() != before
    assert dialog.amount_text() == window.price_button_amount.text()
    assert dialog.lbl_files.text() == "2"


def test_the_window_says_when_nothing_is_open(qapp, fresh_window):
    dialog = fresh_window.show_price_dialog()
    assert dialog.amount_text() == "0 IQD"
    assert "No document" in dialog.lbl_rate.text()
    assert dialog.lbl_files.text() == "0"


def test_copy_puts_the_amount_on_the_clipboard(qapp, fresh_window,
                                               multipage_pdf):
    from PyQt6.QtWidgets import QApplication
    window = open_doc(qapp, fresh_window, multipage_pdf)
    dialog = window.show_price_dialog()
    dialog.btn_copy.click()
    qapp.processEvents()
    assert QApplication.clipboard().text() == "125 IQD"


def test_the_window_is_small(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    dialog = window.show_price_dialog()
    qapp.processEvents()
    assert dialog.width() <= 360
    assert dialog.height() <= 460


def test_many_files_do_not_stretch_the_window(qapp, fresh_window, tmp_path):
    """Twelve open files must leave the height exactly where it was."""
    import fitz
    window = fresh_window

    open_doc(qapp, window, str(_one_page(fitz, tmp_path, 0)))
    dialog = window.show_price_dialog()
    qapp.processEvents()
    height_with_one = dialog.sizeHint().height()

    for i in range(1, 12):
        open_doc(qapp, window, str(_one_page(fitz, tmp_path, i)), new_tab=True)
    qapp.processEvents()

    assert dialog.lbl_files.text() == "12"
    assert dialog.sizeHint().height() == height_with_one


def _one_page(fitz, tmp_path, index):
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), "x")
    path = tmp_path / ("file_%02d.pdf" % index)
    doc.save(str(path))
    doc.close()
    return path


def test_a_very_long_file_list_is_trimmed_in_the_tooltip(qapp, fresh_window,
                                                         tmp_path):
    import fitz
    from ui.price_dialog import MAX_LISTED_FILES
    window = fresh_window
    for i in range(MAX_LISTED_FILES + 3):
        open_doc(qapp, window, str(_one_page(fitz, tmp_path, i)), new_tab=(i > 0))
    dialog = window.show_price_dialog()
    qapp.processEvents()
    assert "and 3 more" in dialog.row_files.toolTip()


def test_no_arabic_in_the_window(qapp, fresh_window, multipage_pdf):
    from PyQt6.QtWidgets import QLabel, QPushButton
    window = open_doc(qapp, fresh_window, multipage_pdf)
    dialog = window.show_price_dialog()
    for kind in (QLabel, QPushButton):
        for widget in dialog.findChildren(kind):
            text = widget.text() + widget.toolTip()
            assert not any("؀" <= ch <= "ۿ" for ch in text), text
