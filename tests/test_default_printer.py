# -*- coding: utf-8 -*-
"""
The printer this program opens on.

Windows has a default printer and it was the wrong one: a counter with nine
machines had a photo printer set as the system default, so every print window
opened on a 3.9 by 5.8 inch sheet. Changing the Windows default would have
changed it for every other program on the machine as well.

So the program keeps its own. It is chosen in the print window, it is
remembered between runs, and nothing outside this program is touched by it.

Design & development: Jaafer Sabah
"""
import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer

from core import app_settings
from PyQt6.QtPrintSupport import QPrinterInfo

from core.pdf_operations import PDFDocument
from ui.print_state import (SESSION_PRINT_SETTINGS, preferred_printer,
                            reset_print_session, set_preferred_printer)


@pytest.fixture(autouse=True)
def own_setting():
    """The choice is stored on disk and outlives the process, so put it back.

    Without this a test run would quietly change which printer the user's own
    copy of the program opens on.
    """
    store = app_settings.settings()
    before = store.value("preferred_printer", None)
    set_preferred_printer("")
    reset_print_session()
    yield
    if before is None:
        store.remove("preferred_printer")
    else:
        store.setValue("preferred_printer", before)
    store.sync()
    reset_print_session()


@pytest.fixture
def a_pdf(tmp_path):
    doc = fitz.open()
    doc.new_page(width=595, height=842)
    path = str(tmp_path / "one.pdf")
    doc.save(path)
    doc.close()
    return path


def installed():
    return [p.printerName() for p in QPrinterInfo.availablePrinters()]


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


# ------------------------------------------------------------- what is stored
def test_nothing_is_chosen_to_begin_with():
    assert preferred_printer() == ""


def test_a_choice_is_remembered():
    set_preferred_printer("Some Printer")
    assert preferred_printer() == "Some Printer"


def test_a_choice_survives_a_new_reader():
    """It is read back through a fresh settings store, as a later run would."""
    set_preferred_printer("Some Printer")
    fresh = app_settings.settings()
    fresh.sync()
    assert fresh.value("preferred_printer") == "Some Printer"


def test_the_choice_can_be_taken_back():
    set_preferred_printer("Some Printer")
    set_preferred_printer("")
    assert preferred_printer() == ""


# ------------------------------------------------- what the print window does
def test_the_window_opens_on_the_chosen_printer(qapp, a_pdf):
    names = installed()
    if len(names) < 2:
        pytest.skip("needs more than one printer")

    system_default = QPrinterInfo.defaultPrinter().printerName()
    other = next((n for n in names if n != system_default), None)
    assert other, "no second printer to choose"
    set_preferred_printer(other)

    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        assert dialog.printer_combo.currentText() == other, (
            "opened on %r instead of the chosen %r"
            % (dialog.printer_combo.currentText(), other))
    finally:
        close(dialog, doc)


def test_it_wins_over_the_printer_last_used(qapp, a_pdf):
    """A one-off job elsewhere must not move where the window opens.

    This is the case the setting exists for: printing one photo on the photo
    printer used to leave the next document pointed at a postcard.
    """
    names = installed()
    if len(names) < 2:
        pytest.skip("needs more than one printer")
    chosen, used_once = names[0], names[1]
    set_preferred_printer(chosen)
    SESSION_PRINT_SETTINGS["printer"] = used_once

    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        assert dialog.printer_combo.currentText() == chosen
    finally:
        close(dialog, doc)


def test_the_last_used_printer_still_wins_when_nothing_is_chosen(qapp, a_pdf):
    """Without a choice, the behaviour is exactly what it was before."""
    names = installed()
    if len(names) < 2:
        pytest.skip("needs more than one printer")
    used_once = names[1]
    SESSION_PRINT_SETTINGS["printer"] = used_once

    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        assert dialog.printer_combo.currentText() == used_once
    finally:
        close(dialog, doc)


def test_a_printer_that_is_gone_is_ignored(qapp, a_pdf):
    """Unplugged, renamed or uninstalled: the window must still open."""
    if not installed():
        pytest.skip("no printers installed")
    set_preferred_printer("A Printer That Is Not Here")

    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        assert dialog.printer_combo.currentText() in installed()
    finally:
        close(dialog, doc)


# ------------------------------------------------------------ the control
def test_the_button_marks_the_printer_on_screen(qapp, a_pdf):
    if not installed():
        pytest.skip("no printers installed")
    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        assert dialog.btn_default_printer.isChecked() is False
        assert "Make this" in dialog.btn_default_printer.text()

        dialog.btn_default_printer.setChecked(True)
        for _ in range(20):
            qapp.processEvents()

        assert preferred_printer() == dialog.printer_combo.currentText()
        assert "This is your default" in dialog.btn_default_printer.text()
    finally:
        close(dialog, doc)


def test_pressing_it_again_takes_the_choice_back(qapp, a_pdf):
    if not installed():
        pytest.skip("no printers installed")
    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        dialog.btn_default_printer.setChecked(True)
        for _ in range(20):
            qapp.processEvents()
        dialog.btn_default_printer.setChecked(False)
        for _ in range(20):
            qapp.processEvents()
        assert preferred_printer() == ""
    finally:
        close(dialog, doc)


def test_the_button_follows_the_printer_you_are_looking_at(qapp, a_pdf):
    """Switching printers must not make another one look like the default."""
    names = installed()
    if len(names) < 2:
        pytest.skip("needs more than one printer")
    set_preferred_printer(names[0])

    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        assert dialog.printer_combo.currentText() == names[0]
        assert dialog.btn_default_printer.isChecked() is True

        dialog.printer_combo.setCurrentIndex(
            dialog.printer_combo.findText(names[1]))
        for _ in range(60):
            qapp.processEvents()
        assert dialog.btn_default_printer.isChecked() is False, \
            "another printer was shown as the default one"

        dialog.printer_combo.setCurrentIndex(
            dialog.printer_combo.findText(names[0]))
        for _ in range(60):
            qapp.processEvents()
        assert dialog.btn_default_printer.isChecked() is True
    finally:
        close(dialog, doc)


# --------------------------------------------------------------- and Windows
def test_windows_keeps_its_own_default(qapp, a_pdf):
    """The whole point: nothing outside this program changes."""
    names = installed()
    if len(names) < 2:
        pytest.skip("needs more than one printer")
    before = QPrinterInfo.defaultPrinter().printerName()
    other = next(n for n in names if n != before)

    doc, dialog = open_dialog(qapp, a_pdf)
    try:
        dialog.printer_combo.setCurrentIndex(
            dialog.printer_combo.findText(other))
        for _ in range(60):
            qapp.processEvents()
        dialog.btn_default_printer.setChecked(True)
        for _ in range(20):
            qapp.processEvents()
    finally:
        close(dialog, doc)

    assert preferred_printer() == other
    assert QPrinterInfo.defaultPrinter().printerName() == before, \
        "the Windows default printer was changed"
