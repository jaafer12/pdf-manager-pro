# -*- coding: utf-8 -*-
"""
Reported: "When I change the printer's settings -- the paper, or anything
else -- the program does not respond."

Two ways in, both ignored:

  * Printer Settings, the driver's own sheet opened from the print window.
    The paper chosen there was read back and dropped, and everything else in
    the sheet (paper type, quality, tray, the driver's own options) never
    reached the job: Qt prints with the printer's saved preferences, not with
    the sheet's answer. Measured on the HP 452dw with A5 and tray 262 chosen:
    the window stayed on A4, the job on A4 and tray 259.

  * Printing Preferences in Windows. The window opened on colour and one side
    whatever the printer was set to, and on the paper remembered from the last
    job even after the preferences had been changed since.

None of these tests changes a real printer's preferences: conftest refuses
it, and the tests of the swap itself use a stand-in printer.

Design & development: Jaafer Sabah
"""
import ctypes
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")

from core import printer_settings as ps  # noqa: E402

A4, A5, LETTER = 9, 11, 1


def devmode(paper=A4, landscape=False, copies=1, duplex="none", grayscale=False,
            tray=None, media=None, extra=b"DRIVER-PRIVATE"):
    """A DEVMODE with a driver's private part on the end, as bytes."""
    dm = ps.DEVMODEW()
    dm.dmDeviceName = "Test Printer"
    dm.dmSize = ctypes.sizeof(ps.DEVMODEW)
    dm.dmDriverExtra = len(extra)
    dm.dmFields = (ps.DM_PAPERSIZE | ps.DM_ORIENTATION | ps.DM_COPIES
                   | ps.DM_DUPLEX | ps.DM_COLOR)
    dm.dmPaperSize = paper
    dm.dmOrientation = ps.DMORIENT_LANDSCAPE if landscape else ps.DMORIENT_PORTRAIT
    dm.dmCopies = copies
    dm.dmDuplex = {"none": 1, "long": 2, "short": 3}[duplex]
    dm.dmColor = ps.DMCOLOR_MONOCHROME if grayscale else ps.DMCOLOR_COLOR
    if tray is not None:
        dm.dmDefaultSource = tray
        dm.dmFields |= ps.DM_DEFAULTSOURCE
    if media is not None:
        dm.dmMediaType = media
        dm.dmFields |= ps.DM_MEDIATYPE
    return bytes(dm) + extra


# ================================================================ reading
def test_describe_reads_what_a_person_changes():
    seen = ps.describe(devmode(paper=A5, landscape=True, copies=3,
                               duplex="short", grayscale=True, tray=262,
                               media=257))
    assert seen["paper_size"] == A5
    assert seen["landscape"] is True
    assert seen["copies"] == 3
    assert seen["duplex"] == "short"
    assert seen["grayscale"] is True
    assert seen["tray"] == 262
    assert seen["media_type"] == 257


def test_the_sheet_opens_on_the_windows_choices():
    """It used to open on the printer's defaults: A4 while A5 was chosen."""
    seed = ps.with_choices(devmode(paper=A4), paper_size=A5, landscape=True,
                           copies=4, duplex="long", grayscale=True)
    seen = ps.describe(seed)
    assert (seen["paper_size"], seen["landscape"], seen["copies"],
            seen["duplex"], seen["grayscale"]) == (A5, True, 4, "long", True)
    assert seed.endswith(b"DRIVER-PRIVATE"), "the driver's own part was lost"


def test_a_form_name_does_not_override_the_paper_chosen():
    data = bytearray(devmode(paper=A4))
    dm = ps.DEVMODEW.from_buffer(data)
    dm.dmFields |= ps.DM_FORMNAME
    del dm
    seed = ps.DEVMODEW.from_buffer_copy(ps.with_choices(bytes(data), paper_size=A5))
    assert not seed.dmFields & ps.DM_FORMNAME
    assert seed.dmPaperSize == A5


def test_a_change_in_the_preferences_is_noticed():
    before = ps.fingerprint(devmode(media=256))
    assert ps.fingerprint(devmode(media=256)) == before
    assert ps.fingerprint(devmode(media=257)) != before          # paper type
    assert ps.fingerprint(devmode(paper=A5, media=256)) != before
    assert ps.fingerprint(devmode(tray=262, media=256)) != before


# ======================================================= the swap itself
class FakeSpooler:
    """This user's saved preferences for one printer, and Qt reopening it."""

    def __init__(self, saved, fail_restore=False, fail_reopen=False):
        self.saved = saved
        self.history = []
        self.fail_restore = fail_restore
        self.fail_reopen = fail_reopen

    def install(self, monkeypatch):
        spooler = self

        class WS:
            def ClosePrinter(self, handle):
                return True

        monkeypatch.setattr(ps, "_winspool", lambda: WS())
        monkeypatch.setattr(ps, "_open", lambda ws, name: "handle")
        monkeypatch.setattr(ps, "_user_devmode", lambda ws, h: spooler.saved)

        def set_user(ws, handle, value):
            if spooler.fail_restore and spooler.history:
                return False
            spooler.history.append(value)
            spooler.saved = value
            return True

        monkeypatch.setattr(ps, "_set_user_devmode", set_user)

    def printer(self):
        spooler = self

        class Engine:
            def setProperty(self, key, value):
                if spooler.fail_reopen:
                    raise RuntimeError("driver fell over")
                spooler.history.append(("qt reopens with", spooler.saved))

        class Printer:
            def printEngine(self):
                return Engine()

        return Printer()


def pending(name):
    from core import app_settings
    return app_settings.settings().value(ps._pending_key(name), None)


def test_qt_reopens_the_printer_with_the_choice_and_the_preferences_come_back(
        monkeypatch):
    original, chosen = devmode(paper=A4), devmode(paper=A5, media=257)
    spooler = FakeSpooler(original)
    spooler.install(monkeypatch)

    assert ps.adopt(spooler.printer(), "Test Printer", chosen) is True
    assert spooler.history == [chosen, ("qt reopens with", chosen), original]
    assert spooler.saved == original
    assert pending("Test Printer") is None


def test_no_preferences_of_this_users_own_are_removed_again(monkeypatch):
    spooler = FakeSpooler(None)
    spooler.install(monkeypatch)
    ps.adopt(spooler.printer(), "Test Printer", devmode(paper=A5))
    assert spooler.history[-1] is None and spooler.saved is None


def test_a_driver_that_falls_over_still_gets_its_preferences_back(monkeypatch):
    original = devmode(paper=A4)
    spooler = FakeSpooler(original, fail_reopen=True)
    spooler.install(monkeypatch)
    assert ps.adopt(spooler.printer(), "Test Printer", devmode(paper=A5)) is False
    assert spooler.saved == original
    assert pending("Test Printer") is None


def test_preferences_left_swapped_are_put_back_at_the_next_start(monkeypatch):
    original = devmode(paper=A4)
    spooler = FakeSpooler(original, fail_restore=True)
    spooler.install(monkeypatch)
    ps.adopt(spooler.printer(), "Test Printer", devmode(paper=A5))
    assert spooler.saved != original
    assert pending("Test Printer") is not None, "nothing kept to put back"

    spooler.fail_restore = False
    assert ps.recover() == 1
    assert spooler.saved == original
    assert pending("Test Printer") is None


# ============================================================ the window
@pytest.fixture
def window(qapp, sample_pdf):
    import ui.print_dialog as pd
    from core.pdf_operations import PDFDocument
    pd.reset_print_session()
    doc = PDFDocument(sample_pdf)
    dialog = pd.PrintDialog(doc)
    # By the clock: a count of turns runs out on a busy machine before
    # Windows has named the printers.
    from PyQt6.QtCore import QElapsedTimer
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 10000 and not dialog.printer_combo.count():
        qapp.processEvents()
    for _ in range(30):
        qapp.processEvents()
    if not dialog.printer_combo.count():
        dialog.close()
        pytest.skip("no printers installed")
    yield dialog
    dialog._wait_for_threads()
    dialog.close()
    doc.close()
    pd.reset_print_session()


def pick_a5_printer(qapp, dialog):
    """A printer whose list has A5 and A4, selected."""
    from PyQt6.QtGui import QPageSize
    for i in range(dialog.printer_combo.count()):
        dialog.printer_combo.setCurrentIndex(i)
        for _ in range(30):
            qapp.processEvents()
        ids = [s.windowsId() for s in dialog._paper_sizes[:dialog._paper_from_driver]]
        if A5 in ids and A4 in ids:
            return dialog.printer_combo.currentText()
    pytest.skip("no printer lists both A4 and A5")


def paper_code(dialog):
    return dialog._paper_sizes[dialog.combo_paper.currentIndex()].windowsId()


def test_the_paper_chosen_in_printer_settings_is_used(qapp, window, monkeypatch):
    name = pick_a5_printer(qapp, window)
    window.combo_paper.setCurrentIndex(
        [s.windowsId() for s in window._paper_sizes].index(A4))
    chosen = devmode(paper=A5, copies=2, grayscale=True, tray=262, media=257)
    seeds, adopted = [], []
    monkeypatch.setattr(ps, "edit", lambda n, h, seed: seeds.append(seed) or chosen)
    monkeypatch.setattr(ps, "adopt",
                        lambda printer, n, dm: adopted.append((n, dm)) or True)

    window._open_prop()
    qapp.processEvents()

    assert paper_code(window) == A5, "the box stayed on the old paper"
    assert window.printer.pageLayout().pageSize().windowsId() == A5
    assert window.spin_copies.value() == 2
    assert window.chk_grayscale.isChecked()
    assert adopted == [(name, chosen)], "the sheet's other choices were dropped"
    assert window.note_driver.isVisibleTo(window)
    # and the sheet had opened on A4, the paper chosen in the window
    assert ps.describe(seeds[0])["paper_size"] == A4


def test_cancelling_the_sheet_changes_nothing(qapp, window, monkeypatch):
    pick_a5_printer(qapp, window)
    before = paper_code(window)
    monkeypatch.setattr(ps, "edit", lambda *a: False)
    monkeypatch.setattr(ps, "adopt", lambda *a: pytest.fail("adopted"))
    window._open_prop()
    assert paper_code(window) == before
    assert not window.note_driver.isVisibleTo(window)


def test_back_to_the_printers_own_settings(qapp, window, monkeypatch):
    pick_a5_printer(qapp, window)
    monkeypatch.setattr(ps, "edit", lambda *a: devmode(paper=A5))
    monkeypatch.setattr(ps, "adopt", lambda *a: True)
    reopened = []
    monkeypatch.setattr(ps, "forget", lambda printer, n: reopened.append(n))
    window._open_prop()
    window._forget_driver_settings()
    assert reopened == [window.printer_combo.currentText()]
    assert window._driver_devmode is None
    assert not window.note_driver.isVisibleTo(window)


def test_another_printer_drops_the_sheets_choices(qapp, window, monkeypatch):
    if window.printer_combo.count() < 2:
        pytest.skip("needs two printers")
    monkeypatch.setattr(ps, "edit", lambda *a: devmode(paper=A4))
    monkeypatch.setattr(ps, "adopt", lambda *a: True)
    window._open_prop()
    other = (window.printer_combo.currentIndex() + 1) % window.printer_combo.count()
    window.printer_combo.setCurrentIndex(other)
    qapp.processEvents()
    assert window._driver_devmode is None
    assert not window.note_driver.isVisibleTo(window)


# ============================================= Printing Preferences in Windows
def with_prefs(monkeypatch, name, prefs):
    real = ps.read_devmode
    monkeypatch.setattr(ps, "read_devmode",
                        lambda n: prefs if n == name else real(n))


def test_the_window_opens_on_the_printers_colour_and_sides(qapp, monkeypatch,
                                                           sample_pdf):
    """It opened on colour and one side whatever the printer was set to."""
    import ui.print_dialog as pd
    from core.pdf_operations import PDFDocument
    pd.reset_print_session()
    name = pd.preferred_printer() or None
    probe = pd.PrintDialog(PDFDocument(sample_pdf))
    # By the clock: a count of turns runs out on a busy machine before
    # Windows has named the printers.
    from PyQt6.QtCore import QElapsedTimer
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 10000 and not probe.printer_combo.count():
        qapp.processEvents()
    name = probe.printer_combo.currentText()
    probe._wait_for_threads()
    probe.close()
    if not name:
        pytest.skip("no printers installed")

    with_prefs(monkeypatch, name, devmode(grayscale=True, duplex="long"))
    dialog = pd.PrintDialog(PDFDocument(sample_pdf))
    try:
        # By the clock: a count of turns runs out on a busy machine before
        # Windows has named the printers.
        from PyQt6.QtCore import QElapsedTimer
        clock = QElapsedTimer()
        clock.start()
        while clock.elapsed() < 10000 and not dialog.printer_combo.count():
            qapp.processEvents()
        for _ in range(30):
            qapp.processEvents()
        assert dialog.printer_combo.currentText() == name
        assert dialog.chk_grayscale.isChecked() is True
        assert dialog.combo_duplex.currentIndex() == 1
    finally:
        dialog._wait_for_threads()
        dialog.close()
        pd.reset_print_session()


def test_a_paper_changed_in_windows_beats_the_one_remembered(qapp, window,
                                                             monkeypatch):
    from ui.print_state import remember_paper
    name = pick_a5_printer(qapp, window)
    a4 = window._paper_sizes[[s.windowsId() for s in window._paper_sizes].index(A4)]

    # A4 was chosen here while the preferences said A4 ...
    remember_paper(name, a4, A4)
    # ... and then the preferences were changed to A5 in Windows.
    with_prefs(monkeypatch, name, devmode(paper=A5))
    window._prefs_seen = {}
    window._refresh_paper_sizes()
    assert paper_code(window) == A5


def test_the_paper_remembered_still_wins_when_windows_did_not_change(
        qapp, window, monkeypatch):
    from ui.print_state import remember_paper
    name = pick_a5_printer(qapp, window)
    a5 = window._paper_sizes[[s.windowsId() for s in window._paper_sizes].index(A5)]
    remember_paper(name, a5, A4)
    with_prefs(monkeypatch, name, devmode(paper=A4))
    window._prefs_seen = {}
    window._refresh_paper_sizes()
    assert paper_code(window) == A5


def test_the_last_job_gives_way_to_preferences_changed_since(qapp, monkeypatch,
                                                             sample_pdf):
    import ui.print_dialog as pd
    from core.pdf_operations import PDFDocument
    pd.reset_print_session()
    first = pd.PrintDialog(PDFDocument(sample_pdf))
    # By the clock: a count of turns runs out on a busy machine before
    # Windows has named the printers.
    from PyQt6.QtCore import QElapsedTimer
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 10000 and not first.printer_combo.count():
        qapp.processEvents()
    name = first.printer_combo.currentText()
    if not name:
        first.close()
        pytest.skip("no printers installed")
    with_prefs(monkeypatch, name, devmode(grayscale=False, media=256))
    first._prefs_seen = {}
    first.chk_grayscale.setChecked(True)
    first._save_session_settings()
    first._wait_for_threads()
    first.close()

    # The paper type is changed in Windows between the two jobs.
    with_prefs(monkeypatch, name, devmode(grayscale=False, media=257))
    second = pd.PrintDialog(PDFDocument(sample_pdf))
    try:
        # By the clock: a count of turns runs out on a busy machine before
        # Windows has named the printers.
        from PyQt6.QtCore import QElapsedTimer
        clock = QElapsedTimer()
        clock.start()
        while clock.elapsed() < 10000 and not second.printer_combo.count():
            qapp.processEvents()
        for _ in range(30):
            qapp.processEvents()
        assert second.chk_grayscale.isChecked() is False, \
            "the last job's settings were put over the new preferences"
    finally:
        second._wait_for_threads()
        second.close()
        pd.reset_print_session()
