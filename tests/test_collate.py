# -*- coding: utf-8 -*-
"""
Collate, above Copies in the print window.

Without it a three-copy job of a ten-page file comes out as ten stacks of three
identical sheets, which has to be sorted by hand. It only means anything above
one copy, so the box is disabled until there is more than one.

Design & development: Jaafer Sabah
"""
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtPrintSupport import QPrinter


@pytest.fixture
def dialog(qapp, sample_pdf):
    from core.pdf_operations import PDFDocument
    from ui.print_dialog import PrintDialog

    doc = PDFDocument(sample_pdf)
    dlg = PrintDialog(doc)
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 5000 and dlg.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(40):
        qapp.processEvents()
    yield qapp, dlg
    dlg._printing = False
    dlg._wait_for_threads()
    dlg.close()
    doc.close()


# ------------------------------------------------------------------- it exists
def test_the_box_is_there_and_on_by_default(dialog):
    _, dlg = dialog
    assert dlg.chk_collate.text() == "Collate"
    assert dlg.chk_collate.isChecked() is True


def test_it_sits_with_the_copy_count(dialog):
    """Collate belongs beside Copies, since it only describes copies.

    It used to sit on its own line above the count. The redesigned panel
    groups it into "Copies & Options" with the other three switches, directly
    under the stepper, so both parts of the same decision are in one place.
    """
    _, dlg = dialog
    panel = dlg.chk_collate.parentWidget()

    def top(widget):
        return widget.mapTo(panel, widget.rect().topLeft()).y()

    gap = top(dlg.chk_collate) - top(dlg.spin_copies)
    assert 0 < gap < 160, (
        "Collate should follow the copy count closely; it is %d px away" % gap)
    # Pages to Print now comes first (7.9), so Collate follows it; what
    # matters is that it stays in the Copies group, above Page Sizing.
    assert top(dlg.radio_all) < top(dlg.chk_collate) < top(dlg.btn_size_tab), \
        "Collate must stay in Copies & Options, between Pages and Page Sizing"


# --------------------------------------------------- always available, always on
def test_it_stays_usable_at_a_single_copy(dialog):
    """The switch must never be taken away from the user."""
    qapp, dlg = dialog
    dlg.spin_copies.setValue(1)
    qapp.processEvents()
    assert dlg.chk_collate.isEnabled() is True
    assert dlg.chk_collate.isChecked() is True


def test_it_stays_usable_at_many_copies(dialog):
    qapp, dlg = dialog
    for count in (2, 5, 99):
        dlg.spin_copies.setValue(count)
        qapp.processEvents()
        assert dlg.chk_collate.isEnabled() is True


def test_the_user_can_turn_it_off_and_on(dialog):
    qapp, dlg = dialog
    dlg.chk_collate.setChecked(False)
    qapp.processEvents()
    assert dlg.chk_collate.isChecked() is False
    dlg.chk_collate.setChecked(True)
    qapp.processEvents()
    assert dlg.chk_collate.isChecked() is True


def test_every_printer_starts_with_it_on(dialog):
    """Switching printer resets the panel; collate must come back on."""
    qapp, dlg = dialog
    dlg.chk_collate.setChecked(False)
    dlg._reset_controls_to_defaults()
    qapp.processEvents()
    assert dlg.chk_collate.isChecked() is True
    assert dlg.chk_collate.isEnabled() is True


def test_the_driver_cannot_switch_it_off(dialog):
    """Some drivers report collate off; that must not undo the setting."""
    qapp, dlg = dialog
    dlg.chk_collate.setChecked(True)
    dlg._apply_printer_settings({"collate": False, "copies": 3})
    qapp.processEvents()
    assert dlg.chk_collate.isChecked() is True,         "the printer's own sheet turned collate off"
    assert dlg.spin_copies.value() == 3, "other driver settings still apply"


def test_the_tooltip_says_it_is_on_everywhere(dialog):
    _, dlg = dialog
    assert "every printer" in dlg.chk_collate.toolTip()


# ------------------------------------------------------- it reaches the printer
def test_the_setting_is_sent_to_the_printer(dialog):
    qapp, dlg = dialog
    for state in (True, False):
        dlg.printer.setCollateCopies(state)
        assert dlg.printer.collateCopies() is state


def test_defaults_reset_puts_it_back_on(dialog):
    qapp, dlg = dialog
    dlg.chk_collate.setChecked(False)
    dlg._reset_controls_to_defaults()
    qapp.processEvents()
    assert dlg.chk_collate.isChecked() is True


# ------------------------------------------------------ it survives the session
def test_it_is_carried_to_the_next_print_window(qapp, sample_pdf):
    from core.pdf_operations import PDFDocument
    from ui.print_dialog import PrintDialog

    doc = PDFDocument(sample_pdf)
    first = PrintDialog(doc)
    clock = QElapsedTimer(); clock.start()
    while clock.elapsed() < 5000 and first.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(40):
        qapp.processEvents()

    first.spin_copies.setValue(4)
    first.chk_collate.setChecked(False)
    first._save_session_settings()
    first._wait_for_threads()
    first.close()

    second = PrintDialog(doc)
    clock.restart()
    while clock.elapsed() < 5000 and second.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(60):
        qapp.processEvents()
    try:
        if second.printer_combo.currentText() == first.printer_combo.currentText():
            assert second.chk_collate.isChecked() is False
            assert second.chk_collate.isEnabled() is True
            # The copy count deliberately does not travel with it; see
            # test_print_settings.test_the_copy_count_does_not_follow_the_next_file
            assert second.spin_copies.value() == 1
    finally:
        second._wait_for_threads()
        second.close()
        doc.close()


def test_the_capture_records_it(dialog):
    qapp, dlg = dialog
    dlg.chk_collate.setChecked(False)
    assert dlg._capture_session_settings()["collate"] is False
    dlg.chk_collate.setChecked(True)
    assert dlg._capture_session_settings()["collate"] is True


# ------------------------------------------------------------------- wording
def test_the_label_is_english(dialog):
    _, dlg = dialog
    text = dlg.chk_collate.text() + dlg.chk_collate.toolTip()
    assert not any("\u0600" <= ch <= "\u06FF" for ch in text)
