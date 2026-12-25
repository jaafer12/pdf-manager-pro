# -*- coding: utf-8 -*-
"""
Printing on both sides.

The choice used to be the last control in a column that scrolls, worded as
"Flip on Long Edge", and it did nothing at all on a printer without a duplex
unit -- two of the nine on this machine. It is now near the top in plain
words, it says which kind of printer you have chosen, and on a printer that
cannot turn the paper it prints one side, waits, and prints the other.

Design & development: Jaafer Sabah

A note on isHidden rather than isVisible below: a widget inside a window that
was never shown on screen reports isVisible() False whatever its own state, so
the assertions ask what the code actually set.
"""
import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer

from core import app_settings
from PyQt6.QtPrintSupport import QPrinterInfo

from core import duplex
from core.pdf_operations import PDFDocument


# ============================================================ the arithmetic
def test_a_sheet_carries_two_pages():
    assert duplex.split_sides([0, 1, 2, 3]) == ([0, 2], [1, 3])


def test_an_odd_page_count_leaves_the_last_back_empty():
    fronts, backs = duplex.split_sides([0, 1, 2, 3, 4])
    assert fronts == [0, 2, 4]
    assert backs == [1, 3]
    assert len(fronts) == len(backs) + 1


def test_one_page_is_one_side_of_one_sheet():
    assert duplex.split_sides([0]) == ([0], [])
    assert duplex.sheet_count([0]) == 1


def test_nothing_to_print_is_nothing_to_split():
    assert duplex.split_sides([]) == ([], [])
    assert duplex.sheet_count([]) == 0


def test_sheets_are_split_not_pages():
    """Two pages to a sheet: sheet one is pages 1-2, its back is pages 3-4."""
    fronts, backs = duplex.split_sides(list(range(8)), per_sheet=2)
    assert fronts == [0, 1, 4, 5]
    assert backs == [2, 3, 6, 7]


def test_the_paper_count_follows_the_pages_on_each_sheet():
    assert duplex.sheet_count(list(range(10))) == 5
    assert duplex.sheet_count(list(range(10)), per_sheet=4) == 2


def test_the_second_pass_can_be_sent_back_to_front():
    assert duplex.backs_in_feed_order([1, 3, 5], True) == [5, 3, 1]
    assert duplex.backs_in_feed_order([1, 3, 5], False) == [1, 3, 5]


def test_reversing_turns_the_sheets_over_not_the_pages_on_them():
    """A reversed job must not come out mirrored within each sheet."""
    order = duplex.backs_in_feed_order([2, 3, 6, 7], True, per_sheet=2)
    assert order == [6, 7, 2, 3]


def test_the_pass_is_described_in_words_a_person_would_use():
    assert duplex.describe_pass(1) == "1 sheet has printed on one side."
    assert duplex.describe_pass(12) == "12 sheets have printed on one side."
    assert "3 copies" in duplex.describe_pass(12, 3)
    assert "36" in duplex.describe_pass(12, 3)


# ================================================= what the printers can do
def test_a_printer_that_is_not_there_cannot_turn_paper(qapp):
    assert duplex.printer_turns_paper_itself("") is False
    assert duplex.printer_turns_paper_itself("No Such Printer") is False


def test_the_answer_is_asked_for_once(qapp):
    """Every query loads the driver, and that is where drivers misbehave."""
    cache = {}
    duplex.printer_turns_paper_itself("No Such Printer", cache)
    assert cache == {"No Such Printer": False}
    cache["No Such Printer"] = True         # if it asked again this would go
    assert duplex.printer_turns_paper_itself("No Such Printer", cache) is True


def test_the_real_printers_are_read_correctly(qapp):
    from PyQt6.QtPrintSupport import QPrinter
    names = [p.printerName() for p in QPrinterInfo.availablePrinters()]
    if not names:
        pytest.skip("no printers installed")
    for name in names:
        info = QPrinterInfo.printerInfo(name)
        expected = any(m != QPrinter.DuplexMode.DuplexNone
                       for m in info.supportedDuplexModes())
        assert duplex.printer_turns_paper_itself(name) is expected, name


# ======================================================== the control itself
@pytest.fixture
def clean_session():
    from ui.print_state import reset_print_session
    reset_print_session()
    yield
    reset_print_session()


@pytest.fixture
def a_pdf(tmp_path):
    doc = fitz.open()
    for _ in range(5):
        doc.new_page(width=595, height=842)
    path = str(tmp_path / "five.pdf")
    doc.save(path)
    doc.close()
    return path


def open_dialog(qapp, path):
    from ui.print_dialog import PrintDialog
    doc = PDFDocument(path)
    dialog = PrintDialog(doc)
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 8000 and dialog.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(80):
        qapp.processEvents()
    return doc, dialog


def close(dialog, doc):
    dialog._wait_for_threads()
    dialog.close()
    doc.close()


def test_a_window_opens_on_one_side(qapp, a_pdf, clean_session):
    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        assert dialog.btn_one_side.isChecked()
        assert dialog.wants_both_sides() is False
        assert dialog.sides_extra.isVisible() is False, \
            "the binding edge is being asked about before both sides are"
    finally:
        close(dialog, doc)


def test_choosing_both_sides_asks_which_edge(qapp, a_pdf, clean_session):
    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        dialog.btn_both_sides.setChecked(True)
        for _ in range(20):
            qapp.processEvents()
        assert dialog.wants_both_sides() is True
        assert dialog.sides_extra.isHidden() is False
        assert dialog.btn_long_edge.isChecked(), "long edge is the usual one"
        assert "book" in dialog.lbl_sides_hint.text()
    finally:
        close(dialog, doc)


def test_the_short_edge_is_described_differently(qapp, a_pdf, clean_session):
    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        dialog.btn_both_sides.setChecked(True)
        dialog.btn_short_edge.setChecked(True)
        for _ in range(20):
            qapp.processEvents()
        assert "notepad" in dialog.lbl_sides_hint.text()
    finally:
        close(dialog, doc)


def test_the_buttons_and_the_stored_value_agree(qapp, a_pdf, clean_session):
    """Two pairs of buttons on screen, one value underneath."""
    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        for setup, expected in (
                (lambda: dialog.btn_one_side.setChecked(True), 0),
                (lambda: dialog.btn_both_sides.setChecked(True), 1),
                (lambda: dialog.btn_short_edge.setChecked(True), 2),
                (lambda: dialog.btn_long_edge.setChecked(True), 1)):
            setup()
            for _ in range(20):
                qapp.processEvents()
            assert dialog.combo_duplex.currentIndex() == expected
    finally:
        close(dialog, doc)


def test_a_restored_setting_moves_the_buttons(qapp, a_pdf, clean_session):
    """Settings come back from the last document by way of that value."""
    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        dialog.combo_duplex.setCurrentIndex(2)
        for _ in range(20):
            qapp.processEvents()
        assert dialog.btn_both_sides.isChecked()
        assert dialog.btn_short_edge.isChecked()

        dialog.combo_duplex.setCurrentIndex(0)
        for _ in range(20):
            qapp.processEvents()
        assert dialog.btn_one_side.isChecked()
        assert dialog.sides_extra.isHidden() is True
    finally:
        close(dialog, doc)


def test_the_window_says_when_the_printer_cannot_do_it(qapp, a_pdf,
                                                       clean_session):
    """One of the printers here has no duplex unit; find it and check."""
    from PyQt6.QtPrintSupport import QPrinter
    without = [p.printerName() for p in QPrinterInfo.availablePrinters()
               if all(m == QPrinter.DuplexMode.DuplexNone
                      for m in p.supportedDuplexModes())]
    with_unit = [p.printerName() for p in QPrinterInfo.availablePrinters()
                 if any(m != QPrinter.DuplexMode.DuplexNone
                        for m in p.supportedDuplexModes())]
    if not without or not with_unit:
        pytest.skip("needs one printer of each kind")

    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        # Both sides is chosen after the printer, not before: choosing a
        # different printer deliberately clears the settings, because another
        # device rarely shares them.
        for name, can_duplex in ((without[0], False), (with_unit[0], True)):
            dialog.printer_combo.setCurrentIndex(
                dialog.printer_combo.findText(name))
            for _ in range(60):
                qapp.processEvents()
            dialog.btn_both_sides.setChecked(True)
            for _ in range(20):
                qapp.processEvents()

            assert dialog._printer_can_duplex is can_duplex, name
            assert dialog.prints_by_hand() is (not can_duplex), name
            assert dialog.note_manual_duplex.isHidden() is can_duplex, name
    finally:
        close(dialog, doc)


# ================================================== the turn-over window
def test_the_turn_window_says_how_many_sheets(qapp):
    from ui.turn_paper_dialog import TurnPaperDialog
    window = TurnPaperDialog(12, copies=1, reverse=True)
    try:
        assert "12 sheets" in window.lbl_said.text()
        assert "turn it over" in window.lbl_said.text()
        assert window.reverse is True
    finally:
        window.close()


def test_the_turn_window_carries_the_order_back(qapp):
    from ui.turn_paper_dialog import TurnPaperDialog
    window = TurnPaperDialog(3, copies=1, reverse=False)
    try:
        assert window.reverse is False
        window.chk_reverse.setChecked(True)
        assert window.reverse is True
    finally:
        window.close()


def test_the_order_is_remembered_for_the_printer(qapp, a_pdf, clean_session):
    """Asked once, not every time. It depends on the printer, not the job."""
    store = app_settings.settings()
    key = "duplex_reverse/A Test Printer"
    before = store.value(key, None)
    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        assert dialog._remembered_reverse("A Test Printer") is True
        dialog._remember_reverse("A Test Printer", False)
        assert dialog._remembered_reverse("A Test Printer") is False
        dialog._remember_reverse("A Test Printer", True)
        assert dialog._remembered_reverse("A Test Printer") is True
    finally:
        close(dialog, doc)
        if before is None:
            store.remove(key)
        else:
            store.setValue(key, before)
        store.sync()


def test_the_buttons_never_disagree_with_the_value(qapp, a_pdf, clean_session):
    """Found by the test above, and worth its own.

    Choosing a different printer clears the settings, and it does so with the
    controls' signals suppressed. The Sides buttons are drawn from the duplex
    value rather than holding it, so nothing told them the value had gone back
    to one side: the window read "Both sides" while it was about to print one.
    Pressing Both sides then did nothing at all, because it was already down.
    """
    names = [p.printerName() for p in QPrinterInfo.availablePrinters()]
    if len(names) < 2:
        pytest.skip("needs more than one printer")

    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        for name in names[:3] + names[:3]:
            dialog.printer_combo.setCurrentIndex(
                dialog.printer_combo.findText(name))
            for _ in range(60):
                qapp.processEvents()
            assert dialog.btn_both_sides.isChecked() == \
                dialog.wants_both_sides(), \
                "%s: the buttons and the value disagree" % name

            dialog.btn_both_sides.setChecked(True)
            for _ in range(20):
                qapp.processEvents()
            assert dialog.wants_both_sides() is True, \
                "%s: pressing Both sides did nothing" % name
    finally:
        close(dialog, doc)
