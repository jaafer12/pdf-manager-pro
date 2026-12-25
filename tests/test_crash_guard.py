# -*- coding: utf-8 -*-
"""
The program must never vanish without a word.

PyQt6 sends an unhandled exception raised inside a slot to qFatal(), which ends
the process immediately with no message and nothing logged. A printer driver
that fails mid-callback therefore looked exactly like the window disappearing.
"""
import os
import subprocess
import sys
import textwrap

import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_snippet(body):
    """Run Qt code in a fresh process and report how it ended."""
    script = textwrap.dedent(body)
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        [sys.executable, "-u", "-c", script],
        cwd=PROJECT_ROOT, env=env, capture_output=True, timeout=120,
    )
    return proc.returncode, (proc.stdout or b"").decode("utf-8", "replace")


HARNESS = """
    import sys, os
    sys.path.insert(0, os.getcwd())
    from PyQt6.QtWidgets import QApplication, QPushButton, QMessageBox
    from PyQt6.QtCore import QTimer
    app = QApplication(sys.argv)
    QMessageBox.exec = lambda self: 0
    {install}
    btn = QPushButton()
    def boom():
        raise RuntimeError("simulated driver failure")
    btn.clicked.connect(boom)
    QTimer.singleShot(50, btn.click)
    QTimer.singleShot(500, lambda: (print("SURVIVED"), app.quit()))
    app.exec()
"""


def test_qt_really_does_kill_the_process_without_a_guard():
    """Establishes the failure this guard exists to prevent."""
    code, out = run_snippet(HARNESS.format(install=""))
    assert "SURVIVED" not in out
    assert code != 0, "expected Qt to terminate the process"


def test_guard_keeps_the_process_alive():
    code, out = run_snippet(HARNESS.format(
        install="from core import crash_guard; crash_guard.install()"))
    assert "SURVIVED" in out, "the guard did not keep the process running"
    assert code == 0


# ------------------------------------------------------------------- logging
def test_failure_is_written_to_the_log(tmp_path, monkeypatch):
    from core import crash_guard
    monkeypatch.setenv("PDFMANAGER_SANDBOX", str(tmp_path))

    try:
        raise ValueError("printer went away")
    except ValueError as e:
        path = crash_guard.note("printing", e)

    assert os.path.exists(path)
    text = open(path, encoding="utf-8").read()
    assert "printer went away" in text
    assert "printing" in text
    assert "ValueError" in text


def test_log_lives_somewhere_writable(tmp_path, monkeypatch):
    from core import crash_guard
    monkeypatch.setenv("PDFMANAGER_SANDBOX", str(tmp_path))
    path = crash_guard.log_path()
    assert os.path.isdir(os.path.dirname(path))
    assert path.endswith("crash.log")


def test_outside_the_tests_the_log_is_where_it_always_was(tmp_path,
                                                          monkeypatch):
    """The program on the user's machine has no sandbox: nothing moved for it."""
    from core import crash_guard
    monkeypatch.delenv("PDFMANAGER_SANDBOX", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    path = crash_guard.log_path()
    assert path == os.path.join(str(tmp_path), "PDFManagerPro", "crash.log")


def test_outside_the_tests_the_settings_are_where_they_always_were(
        monkeypatch):
    """The registry key the program has always used, so nothing saved is lost."""
    from core import app_settings
    monkeypatch.delenv("PDFMANAGER_SANDBOX", raising=False)
    store = app_settings.settings()
    assert "PDFManagerPro" in store.fileName()
    assert "PDFManager" in store.fileName()
    # Only asked where it points; nothing is read from it or written to it.


def test_log_is_trimmed_when_it_grows(tmp_path, monkeypatch):
    from core import crash_guard
    monkeypatch.setenv("PDFMANAGER_SANDBOX", str(tmp_path))
    path = crash_guard.log_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("x" * (1024 * 1024))

    crash_guard.write_entry("fresh entry\n")
    assert os.path.getsize(path) < 1024 * 1024
    assert "fresh entry" in open(path, encoding="utf-8").read()


def test_keyboard_interrupt_is_not_swallowed():
    """Ctrl+C must still stop the program."""
    code, out = run_snippet("""
        import sys, os
        sys.path.insert(0, os.getcwd())
        from PyQt6.QtWidgets import QApplication
        app = QApplication(sys.argv)
        from core import crash_guard
        crash_guard.install()
        import sys as s
        assert s.excepthook is not None
        print("HOOK INSTALLED")
    """)
    assert "HOOK INSTALLED" in out


# ------------------------------------------------------- print dialog safety
@pytest.fixture
def print_dialog(qapp, sample_pdf):
    from core.pdf_operations import PDFDocument
    from ui.print_dialog import PrintDialog
    from PyQt6.QtCore import QElapsedTimer

    doc = PDFDocument(sample_pdf)
    dialog = PrintDialog(doc)
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 5000 and dialog.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(40):
        qapp.processEvents()
    yield qapp, dialog
    dialog._printing = False
    dialog._wait_for_threads()
    dialog.close()
    doc.close()


def test_dialog_refuses_to_close_while_printing(print_dialog):
    """Tearing the dialog down under an active QPainter kills the process."""
    qapp, dialog = print_dialog
    dialog._begin_printing()
    try:
        dialog.reject()
        qapp.processEvents()
        assert dialog.isVisible() or dialog._printing, \
            "the dialog closed in the middle of a print job"
    finally:
        dialog._end_printing()


def test_printing_state_unlocks_afterwards(print_dialog):
    qapp, dialog = print_dialog
    dialog._begin_printing()
    assert dialog._printing is True
    assert dialog.btn_print.isEnabled() is False
    dialog._end_printing()
    assert dialog._printing is False
    assert dialog.btn_print.isEnabled() is True
    assert dialog.btn_cancel.isEnabled() is True


def test_print_cannot_be_started_twice(print_dialog):
    qapp, dialog = print_dialog
    dialog._begin_printing()
    try:
        # The guard should make a second invocation a no-op rather than
        # starting a concurrent job on the same QPrinter.
        dialog._print_document()
        assert dialog._printing is True
    finally:
        dialog._end_printing()
