# -*- coding: utf-8 -*-
"""
Keep the application alive when something unexpected happens, and leave a record.

PyQt6 routes an unhandled Python exception raised inside a slot to qFatal(),
which terminates the process immediately and silently: to the user the window
simply disappears with no message and nothing written down. Printer drivers are
a common source of such surprises, because they run their own modal loops and
can fail in ways Qt reports back as exceptions mid-callback.

Installing a hook turns that into a message the user can read and a log entry we
can act on, instead of a vanished window.

Design & development: Jaafer Sabah
"""

import os
import sys
import traceback
from datetime import datetime

LOG_NAME = "crash.log"
_MAX_LOG_BYTES = 512 * 1024

_installed = False
_reported = set()
_fault_file = None
_last_write_error = None
_parent_getter = None


def log_path() -> str:
    """Somewhere writable that survives reinstalls.

    Asked of app_settings rather than worked out here, so that the tests,
    which set a sandbox folder, write their failures there and not into the
    log of the program being used on the same machine.
    """
    from core import app_settings
    folder = app_settings.data_folder()
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        folder = os.path.expanduser("~")
    return os.path.join(folder, LOG_NAME)


def write_entry(text: str) -> str:
    """Append to the log, trimming it if it has grown large."""
    global _last_write_error
    path = log_path()
    try:
        if os.path.exists(path) and os.path.getsize(path) > _MAX_LOG_BYTES:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                tail = f.read()[-_MAX_LOG_BYTES // 2:]
            with open(path, "w", encoding="utf-8") as f:
                f.write(tail)
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
        _last_write_error = None
    except OSError as e:
        # The dialog used to tell the user their failure had been
        # written to a file that, when this went wrong, never received
        # a word of it. Remember the failure so it can be said out loud.
        _last_write_error = e
    return path


def record(exc_type, exc_value, exc_tb, context: str = "") -> str:
    """Write one failure to the log and return where it went."""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    body = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    header = f"\n{'=' * 72}\n{stamp}"
    if context:
        header += f"  —  {context}"
    header += f"\n{'=' * 72}\n"
    return write_entry(header + body)


def _describe(exc_value) -> str:
    text = str(exc_value).strip()
    return text if text else exc_value.__class__.__name__


def _origin(exc_tb) -> str:
    """The file and line the failure came from, for the message box.

    A message naming only a missing attribute left nothing to work from when
    the log turned out to have no entry in it. Where it happened is the one
    thing that makes a report useful on its own.
    """
    try:
        frames = traceback.extract_tb(exc_tb)
        if not frames:
            return ""
        last = frames[-1]
        return "%s, line %d, in %s" % (os.path.basename(last.filename),
                                       last.lineno, last.name)
    except Exception:
        return ""


def enable_native_fault_log() -> bool:
    """Record faults that Windows delivers instead of Python raising them.

    A COM failure inside a printer driver, or any access violation in native
    code, never reaches sys.excepthook: the process is torn down by the OS with
    nothing written anywhere. faulthandler installs handlers at that level and
    dumps the Python stack to a file first, which turns "the window vanished"
    into a stack trace naming the call that was in flight.

    The file object has to stay open for the lifetime of the process, which is
    why it is held in a module global rather than a local.
    """
    global _fault_file
    if _fault_file is not None:
        return True
    try:
        import faulthandler
        _fault_file = open(log_path(), "a", encoding="utf-8", errors="replace")
        _fault_file.write(
            "%s%s%snative fault handler armed at %s%s"
            % (chr(10), "-" * 72, chr(10),
               datetime.now().strftime("%Y-%m-%d %H:%M:%S"), chr(10)))
        _fault_file.flush()
        faulthandler.enable(file=_fault_file, all_threads=True)
        return True
    except Exception:
        _fault_file = None
        return False


def install(parent_getter=None) -> None:
    """Route unhandled exceptions to the log and a dialog instead of qFatal()."""
    global _installed, _parent_getter
    if parent_getter is not None:
        # main.py installs the hook early, before there is a window,
        # and again once the window exists. The second call used to be
        # discarded, leaving every message box parentless.
        _parent_getter = parent_getter
    if _installed:
        return
    _installed = True
    enable_native_fault_log()

    previous = sys.excepthook

    def hook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            previous(exc_type, exc_value, exc_tb)
            return

        path = record(exc_type, exc_value, exc_tb)

        # Only show the first dialog for a given fault, so a failure that
        # repeats on every repaint cannot bury the user in message boxes.
        signature = (exc_type.__name__, str(exc_value)[:120])
        show = signature not in _reported
        _reported.add(signature)

        try:
            traceback.print_exception(exc_type, exc_value, exc_tb)
        except Exception:
            pass

        if not show:
            return

        try:
            from PyQt6.QtWidgets import QApplication, QMessageBox
            if QApplication.instance() is None:
                return
            parent = None
            if _parent_getter is not None:
                try:
                    parent = _parent_getter()
                except Exception:
                    parent = None

            box = QMessageBox(parent)
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle("Something went wrong")
            box.setText("The last action could not be completed, but the "
                        "program is still running.")
            detail = _describe(exc_value)
            where = _origin(exc_tb)
            if where:
                detail += f"\n{where}"
            if _last_write_error is None:
                detail += f"\n\nDetails were written to:\n{path}"
            else:
                detail += (f"\n\nThe log could not be written:\n"
                           f"{path}\n{_last_write_error}")
            box.setInformativeText(detail)
            box.setStandardButtons(QMessageBox.StandardButton.Ok)
            box.exec()
        except Exception:
            # Never let the handler itself become the thing that kills us.
            pass

    sys.excepthook = hook


def note(context: str, exc: BaseException) -> str:
    """Log a caught exception that was handled, for later diagnosis."""
    return record(type(exc), exc, exc.__traceback__, context)
