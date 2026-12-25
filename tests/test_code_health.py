# -*- coding: utf-8 -*-
"""
Guards on the four weaknesses found in the 4.9 review.

These are not feature tests. They fail when the codebase drifts back towards
the state it was in: one enormous window class, failures disappearing into
bare except clauses, dead code, and no record of a native crash.

Design & development: Jaafer Sabah
"""
import ast
import glob
import io
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def source_files():
    for pattern in ("core/*.py", "ui/*.py", "*.py"):
        for path in glob.glob(os.path.join(ROOT, pattern)):
            if os.path.basename(path).startswith("__"):
                continue
            yield path


def read(path):
    return io.open(path, encoding="utf-8").read()


# ============================================================ 1: native faults
def test_native_faults_are_recorded(tmp_path, monkeypatch):
    """A COM or driver fault never reaches sys.excepthook.

    Windows tears the process down itself, so without faulthandler the log
    stays empty and there is nothing to diagnose from.
    """
    import faulthandler
    from core import crash_guard

    monkeypatch.setenv("PDFMANAGER_SANDBOX", str(tmp_path))
    monkeypatch.setattr(crash_guard, "_fault_file", None)

    assert crash_guard.enable_native_fault_log() is True
    assert faulthandler.is_enabled(), "native faults would still go unrecorded"

    text = read(crash_guard.log_path())
    assert "native fault handler armed" in text


def test_arming_twice_is_harmless(tmp_path, monkeypatch):
    from core import crash_guard
    monkeypatch.setenv("PDFMANAGER_SANDBOX", str(tmp_path))
    monkeypatch.setattr(crash_guard, "_fault_file", None)
    assert crash_guard.enable_native_fault_log() is True
    assert crash_guard.enable_native_fault_log() is True


def test_installing_the_guard_arms_it():
    """install() must not leave native faults uncovered."""
    body = read(os.path.join(ROOT, "core", "crash_guard.py"))
    install = body[body.index("def install("):]
    assert "enable_native_fault_log()" in install[:600]


# =========================================== 1: fewer trips into the driver
def test_paper_sizes_are_asked_for_once_per_printer(qapp):
    """Each QPrinterInfo query loads the driver, and that is where COM fails."""
    from PyQt6.QtPrintSupport import QPrinterInfo
    import ui.print_dialog as pd

    names = [p.printerName() for p in QPrinterInfo.availablePrinters()]
    if not names:
        pytest.skip("no printers installed")

    pd._PAPER_SIZE_CACHE.clear()
    calls = []
    original = QPrinterInfo.printerInfo

    def counted(name):
        calls.append(name)
        return original(name)

    monkey = pytest.MonkeyPatch()
    monkey.setattr(QPrinterInfo, "printerInfo", staticmethod(counted))
    try:
        dialog = pd.PrintDialog.__new__(pd.PrintDialog)
        for _ in range(5):
            dialog._paper_sizes_for(names[0])
        assert len(calls) == 1, "the driver was loaded %d times" % len(calls)
    finally:
        monkey.undo()
        pd._PAPER_SIZE_CACHE.clear()


def test_a_failing_driver_does_not_raise(qapp):
    """A driver that throws must leave the dialog usable."""
    from PyQt6.QtPrintSupport import QPrinterInfo
    import ui.print_dialog as pd

    pd._PAPER_SIZE_CACHE.clear()
    monkey = pytest.MonkeyPatch()

    def explode(name):
        raise RuntimeError("simulated driver failure")

    monkey.setattr(QPrinterInfo, "printerInfo", staticmethod(explode))
    try:
        dialog = pd.PrintDialog.__new__(pd.PrintDialog)
        assert dialog._paper_sizes_for("Nonexistent") == (None, None)
    finally:
        monkey.undo()
        pd._PAPER_SIZE_CACHE.clear()


# ================================================== 2: no file grows unreadable
# One budget, every file, no exceptions. It was main_window.py alone before,
# which is exactly how print_dialog.py reached 1,517 lines unnoticed.
FILE_BUDGET = 1200


def test_no_source_file_is_over_the_budget():
    over = []
    for path in source_files():
        count = len(read(path).splitlines())
        if count > FILE_BUDGET:
            over.append((os.path.relpath(path, ROOT), count))
    over.sort(key=lambda row: -row[1])
    assert not over, (
        "over the %d line budget: %s" % (FILE_BUDGET, over) +
        chr(10) + "Lift a group of methods into a mixin beside the "
        "existing ui/window_*.py and ui/print_*.py files rather than "
        "raising this number.")


def test_the_budget_is_actually_close_to_something():
    """A budget nothing approaches is not a guard, it is decoration."""
    largest = max(len(read(p).splitlines()) for p in source_files())
    assert largest > FILE_BUDGET * 0.5, (
        "the largest file is %d lines against a %d budget; the limit is too "
        "loose to catch anything" % (largest, FILE_BUDGET))


def test_the_window_and_the_print_dialog_are_both_split_up():
    """Both were single files of well over a thousand lines."""
    for module, mixins in (
            ("ui.main_window", ["SessionMixin", "PricingMixin", "ActionsMixin",
                                "ToolsMixin", "PagesMixin", "ThumbnailsMixin",
                                "FilesMixin"]),
            ("ui.print_dialog", ["PrintLayoutMixin", "PrintPreviewMixin",
                                 "PrintSessionMixin"])):
        body = read(os.path.join(ROOT, *module.split(".")) + ".py")
        for mixin in mixins:
            assert mixin in body, "%s is not built from %s" % (module, mixin)


# One function should not be a whole file's worth of work either. Counted in
# statements rather than lines, so that a stylesheet builder returning one very
# long string does not look like the same problem: get_main_stylesheet is 405
# lines and two statements, while _init_ui was 513 lines and 300 of them.
FUNCTION_BUDGET = 160


def statement_count(node):
    return sum(1 for child in ast.walk(node) if isinstance(child, ast.stmt)) - 1


def test_no_function_is_a_wall_of_statements():
    over = []
    for path in source_files():
        for node in ast.walk(ast.parse(read(path))):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            count = statement_count(node)
            if count > FUNCTION_BUDGET:
                over.append((os.path.basename(path), node.name, count))
    over.sort(key=lambda row: -row[2])
    assert not over, (
        "over the %d statement budget: %s" % (FUNCTION_BUDGET, over) +
        chr(10) + "Break it into one builder per section, the way "
        "print_layout._init_ui was.")


def test_the_function_budget_is_close_to_something():
    """Same reasoning as the file budget: a limit nothing nears is decoration."""
    largest = 0
    for path in source_files():
        for node in ast.walk(ast.parse(read(path))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                largest = max(largest, statement_count(node))
    assert largest > FUNCTION_BUDGET * 0.5, (
        "the largest function is %d statements against a %d budget"
        % (largest, FUNCTION_BUDGET))


def test_the_print_window_is_built_section_by_section():
    """_init_ui was 513 lines; it is now a list of calls."""
    from ui.print_layout import PrintLayoutMixin
    for builder in ("_build_printer_section", "_build_paper_section",
                    "_build_copies_section", "_build_pages_section",
                    "_build_sizing_section", "_build_orientation_section",
                    "_build_settings_panel", "_build_preview_panel",
                    "_build_footer"):
        assert callable(getattr(PrintLayoutMixin, builder, None)), builder

    body = read(os.path.join(ROOT, "ui", "print_layout.py"))
    init = body[body.index("def _init_ui"):body.index("def _row")]
    assert len(init.splitlines()) < 40,         "_init_ui has grown back to %d lines" % len(init.splitlines())


def test_every_mixin_is_actually_used():
    from ui.main_window import MainWindow
    from ui.print_dialog import PrintDialog
    from ui.window_session import SessionMixin
    from ui.window_pricing import PricingMixin
    from ui.window_actions import ActionsMixin
    from ui.window_tools import ToolsMixin
    from ui.window_pages import PagesMixin
    from ui.window_thumbnails import ThumbnailsMixin
    from ui.window_files import FilesMixin
    from ui.print_layout import PrintLayoutMixin
    from ui.print_preview import PrintPreviewMixin
    from ui.print_session import PrintSessionMixin

    for mixin in (SessionMixin, PricingMixin, ActionsMixin, ToolsMixin,
                  PagesMixin, ThumbnailsMixin, FilesMixin):
        assert issubclass(MainWindow, mixin), mixin.__name__
    for mixin in (PrintLayoutMixin, PrintPreviewMixin, PrintSessionMixin):
        assert issubclass(PrintDialog, mixin), mixin.__name__


@pytest.mark.parametrize("name", [
    "save_session", "restore_session", "forget_session",
    "close_all_documents", "toggle_pin", "remove_recent",
    "_ordered_recent", "_clear_recent",
    "set_price_mode", "set_sides_mode", "job_price", "_update_price",
    "_create_actions", "_create_menus",
    "show_merge_dialog", "show_split_dialog", "show_convert_dialog",
    "show_print_dialog", "compress_file", "extract_text", "show_about",
])
def test_nothing_was_lost_in_the_move(name):
    """Every lifted method must still be reachable on the window."""
    from ui.main_window import MainWindow
    assert callable(getattr(MainWindow, name, None)), name


def test_no_method_is_defined_twice():
    """A stale copy left behind in main_window.py would silently win."""
    from ui.main_window import MainWindow

    seen = {}
    for cls in reversed(MainWindow.__mro__):
        if not cls.__module__.startswith(("ui.", "__main__")):
            continue
        for attr, value in vars(cls).items():
            if not callable(value) or attr.startswith("__"):
                continue
            if attr in seen and seen[attr] != cls.__module__:
                raise AssertionError(
                    "%s is defined in both %s and %s"
                    % (attr, seen[attr], cls.__module__))
            seen[attr] = cls.__module__


# ================================================= 3: failures left in silence
ALLOWED_SILENT = 20


def silent_swallows(path):
    """except clauses whose whole body is `pass`, with no comment on it."""
    tree = ast.parse(read(path))
    found = []
    lines = read(path).splitlines()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        if len(node.body) != 1 or not isinstance(node.body[0], ast.Pass):
            continue
        text = lines[node.body[0].lineno - 1]
        if "#" in text:            # a documented, deliberate swallow
            continue
        found.append((os.path.basename(path), node.lineno))
    return found


def test_failures_are_not_thrown_away_silently():
    """Bare `except: pass` is what hid the search bug for a whole release."""
    found = []
    for path in source_files():
        found.extend(silent_swallows(path))
    assert len(found) <= ALLOWED_SILENT, (
        "%d undocumented `except: pass` clauses: %s\nEither log it with "
        "crash_guard.note, narrow the exception, or say on the line why "
        "swallowing it is right." % (len(found), found))


def test_no_bare_except_clauses():
    """A bare `except:` also swallows Ctrl+C and SystemExit."""
    offenders = []
    for path in source_files():
        for node in ast.walk(ast.parse(read(path))):
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                offenders.append((os.path.basename(path), node.lineno))
    assert not offenders, offenders


def test_the_settings_writes_report_failure():
    """Losing the session or the recent list must leave a trace."""
    for path, count in (("ui/main_window.py", 3), ("ui/window_session.py", 3)):
        body = read(os.path.join(ROOT, path))
        # Settings are opened through core.app_settings now; a file that no
        # longer touches them has nothing to report.
        if "app_settings" not in body and "QSettings" not in body:
            continue
        assert body.count("crash_guard.note") >= min(count, 1), path


# ==================================================================== 4: dead
def test_no_unreachable_placeholders():
    """A method that only raises NotImplementedError and nobody calls."""
    everything = "".join(read(p) for p in source_files())
    for path in source_files():
        tree = ast.parse(read(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            body = [n for n in node.body if not isinstance(n, ast.Expr)]
            only_raise = (len(body) == 1 and isinstance(body[0], ast.Raise))
            if not only_raise:
                continue
            raised = ast.dump(body[0])
            if "NotImplementedError" not in raised:
                continue
            # Abstract hooks are fine: they are meant to be overridden.
            if len(everything.split("def %s(" % node.name)) > 2:
                continue
            raise AssertionError(
                "%s.%s only raises NotImplementedError and nothing overrides "
                "or calls it" % (os.path.basename(path), node.name))


def test_the_printer_has_no_dead_preview():
    body = read(os.path.join(ROOT, "core", "printer.py"))
    assert "render_preview" not in body, \
        "the preview is rendered in the print dialog; this was dead code"


def test_nothing_opens_the_real_settings_directly():
    """Every read and write goes through core.app_settings.

    Fifteen places each opened the registry key themselves, which is how the
    test suite came to write into the settings of the program in daily use.
    One direct call is enough to bring that back.
    """
    offenders = []
    for path in source_files():
        if os.path.basename(path) == "app_settings.py":
            continue
        body = read(path)
        if 'QSettings("PDFManagerPro"' in body:
            offenders.append(os.path.relpath(path, ROOT))
    assert not offenders, offenders


def test_the_tests_are_sandboxed():
    from core import app_settings, crash_guard
    box = app_settings.sandbox()
    assert box, "the suite is running against the real settings"
    assert crash_guard.log_path().startswith(box), \
        "the suite is writing into the real error log"
    store = app_settings.settings()
    # Qt answers with forward slashes; compare the paths, not the spelling.
    where = os.path.normcase(os.path.normpath(store.fileName()))
    assert where.startswith(os.path.normcase(os.path.normpath(box))), where


def test_no_name_is_used_that_was_never_defined():
    """A name used in a file that never imports it fails only when clicked.

    Splitting the main window into mixins left three imports behind in
    ui/window_tools.py, and Help > About and Tools > Compress both stopped
    with NameError -- in the shipped program, for as long as nobody pressed
    them. Nothing notices this until the line runs; pyflakes notices it
    without running anything.
    """
    pyflakes_api = pytest.importorskip("pyflakes.api")
    from pyflakes import messages

    class Collect:
        def __init__(self):
            self.found = []

        def unexpectedError(self, filename, message):
            self.found.append((filename, "cannot read", str(message)))

        def syntaxError(self, filename, message, *rest):
            self.found.append((filename, "syntax", str(message)))

        def flake(self, message):
            if isinstance(message, messages.UndefinedName):
                self.found.append((os.path.relpath(message.filename, ROOT),
                                   message.lineno, message.message_args[0]))

    reporter = Collect()
    for path in source_files():
        pyflakes_api.check(read(path), path, reporter)
    assert not reporter.found, reporter.found

