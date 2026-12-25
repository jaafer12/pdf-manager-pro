# -*- coding: utf-8 -*-
"""
Shared pytest fixtures.

Every GUI test runs on the offscreen platform so the suite works headless and
never steals focus, and message boxes are stubbed so a stray dialog can never
hang a run.

Design & development: Jaafer Sabah — جعفر صباح
"""
import os
import sys

import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Before anything from the program is imported: its settings and its error log
# go to a folder of their own for this run. Without it, the suite wrote into
# the registry and the log of the copy of the program in daily use on this same
# machine -- it filled the error log with 190 entries of its own, rewrote the
# Recent Files list, and cleared the printer chosen as the program's default.
import tempfile as _tempfile

_SANDBOX = _tempfile.mkdtemp(prefix="pdfmanager-tests-")
os.environ["PDFMANAGER_SANDBOX"] = _SANDBOX


@pytest.fixture(scope="session")
def qapp():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(autouse=True)
def no_remembered_paper():
    """Every test starts with no paper remembered for any printer.

    The sandbox lives for the whole run, and the print window remembers the
    last sheet chosen on each printer. One test choosing A5 on all nine
    printers left every later test finding A5 where it expected the printer's
    own default -- a photo printer opening on A5 instead of a postcard.
    """
    from core import app_settings
    store = app_settings.settings()
    store.remove("paper")
    store.remove("paper_prefs")
    store.sync()
    yield


@pytest.fixture(autouse=True)
def printer_preferences_untouched(monkeypatch):
    """No test may change this machine's printer preferences.

    The print window swaps them for a moment to hand Qt the choices made in
    Printer Settings (core.printer_settings.adopt). A test that got there
    with a real printer would be changing the preferences of a real machine,
    and its note for putting them back would sit in the test sandbox, where
    the program never looks. Any attempt is recorded and fails the test; the
    tests of adopt itself put a stand-in of their own over this one.
    """
    from core import printer_settings
    attempts = []

    def refuse(_ws, _handle, devmode):
        attempts.append(devmode)
        return False

    monkeypatch.setattr(printer_settings, "_set_user_devmode", refuse)
    yield
    assert not attempts, "a test tried to change real printer preferences"


@pytest.fixture(autouse=True)
def no_modal_dialogs(monkeypatch):
    """Stub the blocking message boxes so a test can never stall on a dialog."""
    from PyQt6.QtWidgets import QMessageBox
    for name in ("warning", "critical", "information", "question", "about"):
        monkeypatch.setattr(
            QMessageBox, name,
            staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes),
            raising=False,
        )


@pytest.fixture
def sample_pdf():
    """Path to the one-page PDF kept in the repo."""
    path = os.path.join(PROJECT_ROOT, "test.pdf")
    if not os.path.exists(path):
        pytest.skip("test.pdf missing")
    return path


@pytest.fixture
def multipage_pdf(tmp_path):
    """A five-page PDF built on the fly."""
    import fitz
    doc = fitz.open()
    for i in range(5):
        page = doc.new_page()
        page.insert_text((72, 100), f"Page number {i + 1}")
    out = tmp_path / "multipage.pdf"
    doc.save(str(out))
    doc.close()
    return str(out)


@pytest.fixture
def searchable_pdf(tmp_path):
    """A PDF with known words, for the search tests."""
    import fitz
    doc = fitz.open()
    phrases = [
        "The quick brown fox jumps over the lazy dog",
        "Invoice total amount due today",
        "The fox returns to the forest",
    ]
    for text in phrases:
        page = doc.new_page()
        page.insert_text((72, 120), text, fontsize=16)
    out = tmp_path / "searchable.pdf"
    doc.save(str(out))
    doc.close()
    return str(out)


@pytest.fixture
def sample_images(tmp_path):
    """Three small JPEGs."""
    from PIL import Image
    paths = []
    for i, colour in enumerate([(220, 80, 80), (80, 140, 220), (90, 200, 120)]):
        p = tmp_path / f"img{i + 1}.jpg"
        Image.new("RGB", (600, 800), colour).save(str(p), "JPEG")
        paths.append(str(p))
    return paths


@pytest.fixture(scope="module")
def main_window(qapp):
    """A MainWindow that is fully torn down, threads included.

    Leaving a worker running past the end of a test aborts the whole run rather
    than failing one case, so teardown is explicit here.
    """
    from ui.main_window import MainWindow

    window = MainWindow()
    window.show()
    yield window

    for i in range(window.tab_widget.count()):
        tab = window.tab_widget.widget(i)
        bar = getattr(tab, "search_bar", None)
        if bar is not None:
            bar._stop_worker()
        loader = getattr(tab, "thumbnail_loader", None)
        if loader is not None and loader.isRunning():
            loader.cancel()
            loader.wait(3000)

    window.close()
    window.deleteLater()
    for _ in range(10):
        qapp.processEvents()


@pytest.fixture
def fresh_window(qapp, main_window):
    """The shared window, reset to a clean state before each test.

    Creating and destroying a QMainWindow per test churns Qt internals enough to
    abort the interpreter, so the suite reuses one window and resets it instead.
    """
    _reset_window(qapp, main_window)
    yield main_window
    _reset_window(qapp, main_window)


def _reset_window(qapp, window):
    for i in range(window.tab_widget.count()):
        tab = window.tab_widget.widget(i)
        bar = getattr(tab, "search_bar", None)
        if bar is not None:
            bar._stop_worker()
            bar.setVisible(False)
            bar.input.clear()
            bar.chk_case.setChecked(False)
            bar.clear_results()
        loader = getattr(tab, "thumbnail_loader", None)
        if loader is not None and loader.isRunning():
            loader.cancel()
            loader.wait(3000)

    while window.tab_widget.count() > 1:
        window.close_file(confirm=False)
        window.tab_widget.removeTab(window.tab_widget.count() - 1)
    window.close_file(confirm=False)
    for _ in range(10):
        qapp.processEvents()
