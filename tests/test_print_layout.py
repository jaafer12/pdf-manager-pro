# -*- coding: utf-8 -*-
"""
The redesigned print window: the controls it gained, and the shape it keeps.

Nothing from the old panel was removed in the redesign, so the first test here
is the one that proves it.

Design & development: Jaafer Sabah
"""
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtWidgets import QWidget


@pytest.fixture
def dialog(qapp, multipage_pdf):
    from core.pdf_operations import PDFDocument
    from ui.print_dialog import PrintDialog

    doc = PDFDocument(multipage_pdf)
    dlg = PrintDialog(doc)
    # These tests measure real geometry, and Qt only lays a widget out once it
    # has been shown, so an unshown dialog reports every size as zero.
    dlg.resize(1400, 940)
    dlg.show()
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 5000 and dlg.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(60):
        qapp.processEvents()
    yield qapp, dlg
    dlg._printing = False
    dlg._wait_for_threads()
    dlg.close()
    doc.close()


# ================================================== nothing was lost
EVERY_CONTROL = [
    "printer_combo", "combo_paper", "btn_page_setup", "btn_prop",
    "spin_copies", "chk_collate", "chk_grayscale", "chk_first_mark",
    "radio_all", "radio_current", "radio_pages", "line_pages",
    "combo_odd_even", "btn_size_tab", "btn_multi_tab",
    "radio_fit", "radio_actual", "radio_shrink", "radio_custom", "spin_scale",
    "combo_pps", "combo_direction", "chk_page_border",
    "radio_auto_orient", "radio_portrait", "radio_landscape", "combo_duplex",
    "lbl_preview", "lbl_doc_size", "lbl_page_count", "btn_prev", "btn_next",
    "btn_print", "btn_cancel",
]


@pytest.mark.parametrize("name", EVERY_CONTROL)
def test_the_redesign_kept_every_control(dialog, name):
    _, dlg = dialog
    assert getattr(dlg, name, None) is not None, name


def test_the_switch_columns_fit_the_panel(dialog):
    """Two switches to a row must fit side by side, labels and all.

    The panel was too narrow for its own contents once, and the end of "Red 1
    on the first sheet" was sliced off. Measuring the labels rather than their
    laid-out geometry keeps this honest on any platform, and it fails the
    moment someone lengthens one of them past what the panel can hold.
    """
    _, dlg = dialog
    panel = next(w for w in dlg.findChildren(QWidget)
                 if w.objectName() == "settingsPanel")
    usable = panel.width() - 40          # panel and scroll-area margins

    rows = ((dlg.chk_grayscale, dlg.chk_reverse),
            (dlg.chk_collate, dlg.chk_first_mark))
    for left, right in rows:
        needed = left.sizeHint().width() + right.sizeHint().width() + 14
        assert needed <= usable, (
            "%r and %r need %d px of a %d px panel"
            % (left.text(), right.text(), needed, usable))


def test_the_four_switches_are_all_visible(dialog):
    _, dlg = dialog
    for box in (dlg.chk_grayscale, dlg.chk_reverse,
                dlg.chk_collate, dlg.chk_first_mark):
        assert box.isVisible(), box.text()
        assert box.width() >= box.sizeHint().width(), \
            "%r is narrower than its own label" % box.text()


# =============================================================== reverse pages
def test_reverse_starts_off(dialog):
    _, dlg = dialog
    assert dlg.chk_reverse.isChecked() is False


def test_reverse_flips_the_order_sent_to_the_printer(dialog):
    qapp, dlg = dialog
    dlg.radio_all.setChecked(True)
    dlg.chk_reverse.setChecked(False)
    dlg._update_pages()
    forward = list(dlg.pages_to_print)
    assert forward == sorted(forward)

    dlg.chk_reverse.setChecked(True)
    dlg._update_pages()
    assert list(dlg.pages_to_print) == list(reversed(forward))


def test_reverse_keeps_the_same_pages(dialog):
    """It changes the order, never which pages go out."""
    qapp, dlg = dialog
    dlg.radio_all.setChecked(True)
    dlg.chk_reverse.setChecked(False)
    dlg._update_pages()
    before = set(dlg.pages_to_print)
    dlg.chk_reverse.setChecked(True)
    dlg._update_pages()
    assert set(dlg.pages_to_print) == before


def test_reverse_applies_after_the_subset_filter(dialog):
    qapp, dlg = dialog
    dlg.radio_all.setChecked(True)
    dlg.combo_odd_even.setCurrentIndex(1)          # odd pages only
    dlg.chk_reverse.setChecked(True)
    dlg._update_pages()
    pages = list(dlg.pages_to_print)
    assert pages == sorted(pages, reverse=True)
    assert all(p % 2 == 0 for p in pages), "the subset filter was undone"
    dlg.combo_odd_even.setCurrentIndex(0)


def test_reverse_survives_the_session(dialog):
    _, dlg = dialog
    dlg.chk_reverse.setChecked(True)
    assert dlg._capture_session_settings()["reverse"] is True
    dlg.chk_reverse.setChecked(False)
    assert dlg._capture_session_settings()["reverse"] is False


# =================================================================== the stepper
def test_the_plus_button_adds_a_copy(dialog):
    qapp, dlg = dialog
    dlg.spin_copies.setValue(1)
    dlg.btn_copies_more.click()
    qapp.processEvents()
    assert dlg.spin_copies.value() == 2


def test_the_minus_button_removes_one(dialog):
    qapp, dlg = dialog
    dlg.spin_copies.setValue(4)
    dlg.btn_copies_less.click()
    qapp.processEvents()
    assert dlg.spin_copies.value() == 3


def test_the_stepper_will_not_go_below_one(dialog):
    qapp, dlg = dialog
    dlg.spin_copies.setValue(1)
    for _ in range(3):
        dlg.btn_copies_less.click()
        qapp.processEvents()
    assert dlg.spin_copies.value() == 1


def test_the_value_can_still_be_typed(dialog):
    """The spin box remains the value: only its own arrows were hidden."""
    _, dlg = dialog
    dlg.spin_copies.setValue(37)
    assert dlg.spin_copies.value() == 37


# ============================================================ preview controls
def test_the_preview_reports_the_scale_it_used(dialog):
    _, dlg = dialog
    assert dlg.lbl_zoom.text().endswith("%")
    assert 1 <= dlg._preview_zoom <= 400


def test_zooming_in_enlarges_the_drawn_sheet(dialog):
    qapp, dlg = dialog
    before = dlg.lbl_preview.pixmap().width()
    dlg._step_preview_zoom(40)
    qapp.processEvents()
    assert dlg.lbl_preview.pixmap().width() > before
    assert dlg._preview_fit is False


def test_fit_goes_back_to_sizing_by_the_window(dialog):
    qapp, dlg = dialog
    dlg._step_preview_zoom(60)
    qapp.processEvents()
    dlg._fit_preview()
    qapp.processEvents()
    assert dlg._preview_fit is True


def test_the_preview_scale_never_leaves_its_range(dialog):
    qapp, dlg = dialog
    for _ in range(60):
        dlg._step_preview_zoom(10)
    assert dlg._preview_zoom <= 400
    for _ in range(80):
        dlg._step_preview_zoom(-10)
    assert dlg._preview_zoom >= 25
    dlg._fit_preview()


def test_the_preview_scale_does_not_reach_the_printer(dialog):
    """It is a viewing aid, and must not appear in what is printed."""
    qapp, dlg = dialog
    dlg._step_preview_zoom(50)
    assert "zoom" not in dlg._capture_session_settings()
    dlg._fit_preview()


def test_first_and_last_jump_to_the_ends(dialog):
    qapp, dlg = dialog
    dlg._update_pages()
    dlg._last_sheet()
    qapp.processEvents()
    assert dlg.current_preview_sheet == dlg.total_sheets - 1
    dlg._first_sheet()
    qapp.processEvents()
    assert dlg.current_preview_sheet == 0


def test_the_end_stops_are_disabled_at_the_ends(dialog):
    qapp, dlg = dialog
    dlg._first_sheet()
    qapp.processEvents()
    assert dlg.btn_prev.isEnabled() is False
    assert dlg.btn_first.isEnabled() is False
    assert dlg.btn_next.isEnabled() is True

    dlg._last_sheet()
    qapp.processEvents()
    assert dlg.btn_next.isEnabled() is False
    assert dlg.btn_last.isEnabled() is False
    dlg._first_sheet()


# =================================================================== the wording
def test_every_label_is_english(dialog):
    _, dlg = dialog
    from PyQt6.QtWidgets import QLabel, QCheckBox, QRadioButton, QPushButton
    for kind in (QLabel, QCheckBox, QRadioButton, QPushButton):
        for widget in dlg.findChildren(kind):
            text = widget.text() + widget.toolTip()
            assert not any("؀" <= ch <= "ۿ" for ch in text), text
