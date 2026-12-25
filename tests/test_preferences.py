# -*- coding: utf-8 -*-
"""Theme mode, save backup, recent-file pinning and session restore."""
import os
import shutil

import pytest
from PyQt6.QtCore import QSettings


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch, tmp_path):
    """Keep tests out of the real registry / user settings."""
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    settings = QSettings("PDFManagerProTest", "PDFManagerTest")
    settings.clear()
    yield settings
    settings.clear()


# --------------------------------------------------------------------- theme
def test_theme_modes_are_known():
    from ui import styles
    assert set(styles.THEME_MODES) == {"system", "light", "dark"}


def test_pinning_light_and_dark():
    from ui import styles
    assert styles.set_theme_mode("dark") is True
    assert styles.is_dark() is True
    assert styles.set_theme_mode("light") is False
    assert styles.is_dark() is False


def test_system_mode_follows_the_desktop(qapp, monkeypatch):
    # The palette and the functions that decide it live in ui.theme; ui.styles
    # re-exports them. Patching has to name the module the caller actually
    # looks the function up in, which is ui.theme.
    from ui import styles, theme
    monkeypatch.setattr(theme, "system_prefers_dark", lambda: True)
    assert styles.set_theme_mode("system") is True
    monkeypatch.setattr(theme, "system_prefers_dark", lambda: False)
    assert styles.load_saved_theme() is False


def test_toggling_pins_the_choice(qapp, monkeypatch):
    """A manual toggle must stop the system overriding the user."""
    from ui import styles, theme
    styles.set_theme_mode("system")
    monkeypatch.setattr(theme, "system_prefers_dark", lambda: False)
    styles.load_saved_theme()
    assert styles.is_dark() is False

    styles.toggle_theme()
    assert styles.is_dark() is True
    assert styles.get_theme_mode() == "dark"
    # the system saying "light" must no longer win
    assert styles.load_saved_theme() is True


def test_system_detection_never_raises(qapp):
    from ui import styles
    assert isinstance(styles.system_prefers_dark(), bool)


# -------------------------------------------------------------------- backup
def test_first_save_writes_a_backup(qapp, fresh_window, tmp_path, multipage_pdf):
    target = str(tmp_path / "editme.pdf")
    shutil.copy(multipage_pdf, target)

    fresh_window.open_file(target)
    for _ in range(120):
        qapp.processEvents()

    from core import backups
    before = set(backups.all_copies())
    fresh_window.pdf_doc.delete_pages([0, 1])
    fresh_window.save_file()
    qapp.processEvents()

    kept = [p for p in backups.all_copies() if p not in before]
    assert len(kept) == 1, "no backup written before the overwrite"
    backup = kept[0]
    assert os.path.basename(backup).startswith("editme (before ")
    assert os.path.dirname(backup) == backups.folder()
    assert not os.path.exists(target + ".bak"), "a copy was left beside the file"

    import fitz
    with fitz.open(backup) as doc:
        assert doc.page_count == 5, "backup should hold the pre-edit document"
    with fitz.open(target) as doc:
        assert doc.page_count == 3


def test_backup_is_written_only_once(qapp, fresh_window, tmp_path, multipage_pdf):
    target = str(tmp_path / "once.pdf")
    shutil.copy(multipage_pdf, target)
    fresh_window.open_file(target)
    for _ in range(120):
        qapp.processEvents()

    from core import backups
    before = set(backups.all_copies())
    fresh_window.pdf_doc.delete_pages([0])
    fresh_window.save_file()
    kept = [p for p in backups.all_copies() if p not in before]
    first = os.path.getmtime(kept[0])

    fresh_window.pdf_doc.delete_pages([0])
    fresh_window.save_file()
    assert [p for p in backups.all_copies() if p not in before] == kept, \
        "a second copy was kept in the same session"
    assert os.path.getmtime(kept[0]) == first, \
        "the backup was overwritten and lost the original"


# ------------------------------------------------------------ recent pinning
def test_pin_and_unpin(qapp, fresh_window, multipage_pdf):
    fresh_window._save_pinned([])
    fresh_window.toggle_pin(multipage_pdf)
    assert multipage_pdf in fresh_window._pinned_recent()
    fresh_window.toggle_pin(multipage_pdf)
    assert multipage_pdf not in fresh_window._pinned_recent()
    fresh_window._save_pinned([])


def test_pinned_entries_sort_first(qapp, fresh_window, tmp_path, multipage_pdf):
    import fitz
    other = str(tmp_path / "other.pdf")
    doc = fitz.open(); doc.new_page(); doc.save(other); doc.close()

    fresh_window._save_pinned([])
    fresh_window._recent_files = [other, multipage_pdf]
    fresh_window.toggle_pin(multipage_pdf)
    try:
        assert fresh_window._ordered_recent()[0] == multipage_pdf
    finally:
        fresh_window._save_pinned([])


def test_removing_an_entry_drops_it_everywhere(qapp, fresh_window, multipage_pdf):
    fresh_window._recent_files = [multipage_pdf]
    fresh_window.toggle_pin(multipage_pdf)
    fresh_window.remove_recent(multipage_pdf)
    assert multipage_pdf not in fresh_window._recent_files
    assert multipage_pdf not in fresh_window._pinned_recent()


# ------------------------------------------------------------------ session
# The program no longer reopens what was on screen last time. Closing it is a
# clean break: every document is closed, nothing is stored, and the next start
# is an empty window.

def test_closing_forgets_everything(qapp, fresh_window, multipage_pdf):
    from core import app_settings
    fresh_window.open_file(multipage_pdf)
    for _ in range(120):
        qapp.processEvents()

    fresh_window.save_session()
    stored = app_settings.settings().value("session", None)
    assert not stored, "the open documents were written down: %r" % (stored,)


def test_nothing_is_reopened(qapp, fresh_window, multipage_pdf):
    """Even a session left by an older version must not come back."""
    from core import app_settings
    app_settings.settings().setValue("session", [f"2|{multipage_pdf}"])

    assert fresh_window.restore_session() == 0
    for _ in range(60):
        qapp.processEvents()
    assert app_settings.settings().value("session", None) in (None, "", [])


def test_forgetting_is_safe_when_there_is_nothing_to_forget(qapp, fresh_window):
    fresh_window.forget_session()
    fresh_window.forget_session()


def test_closing_releases_every_document(qapp, fresh_window, multipage_pdf,
                                         sample_pdf):
    fresh_window.open_file(multipage_pdf)
    for _ in range(120):
        qapp.processEvents()
    fresh_window._add_new_tab()
    fresh_window.open_file(sample_pdf)
    for _ in range(120):
        qapp.processEvents()
    assert fresh_window.total_page_count() > 0

    assert fresh_window.close_all_documents() == 2
    qapp.processEvents()

    assert fresh_window.total_page_count() == 0
    assert fresh_window.pdf_doc is None


def test_closing_twice_does_no_harm(qapp, fresh_window, multipage_pdf):
    fresh_window.open_file(multipage_pdf)
    for _ in range(120):
        qapp.processEvents()
    assert fresh_window.close_all_documents() == 1
    assert fresh_window.close_all_documents() == 0


# --------------------------------------------------------------- the split
# styles.py was 1,150 lines and fifty short of the health budget. It is now
# three files, and every name it used to expose is still reachable from it.

def test_styles_still_exposes_everything_it_used_to(qapp):
    from ui import styles
    for name in ("LIGHT_THEME", "DARK_THEME", "THEME_MODES",
                 "get_current_theme", "is_dark", "system_prefers_dark",
                 "get_theme_mode", "set_theme_mode", "load_saved_theme",
                 "toggle_theme", "get_main_stylesheet",
                 "get_sidebar_stylesheet", "get_home_stylesheet",
                 "get_statusbar_pill_stylesheet", "get_print_dialog_stylesheet",
                 "get_price_dialog_stylesheet", "get_convert_dialog_stylesheet",
                 "get_merge_dialog_stylesheet", "get_search_bar_stylesheet",
                 "get_thumbnail_stylesheet", "get_drop_zone_stylesheet",
                 "get_drop_zone_active_stylesheet"):
        assert hasattr(styles, name), name


def test_the_dialog_stylesheets_do_not_import_styles(qapp):
    """That import would be a circle, since styles re-exports them."""
    import io as _io
    import os as _os
    root = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    body = _io.open(_os.path.join(root, "ui", "styles_dialogs.py"),
                    encoding="utf-8").read()
    assert "from ui.styles import" not in body
    assert "import ui.styles" not in body


def test_every_stylesheet_changes_with_the_theme(qapp):
    """A stylesheet that ignores the palette would look wrong in one mode."""
    from ui import styles
    builders = [styles.get_main_stylesheet, styles.get_sidebar_stylesheet,
                styles.get_home_stylesheet, styles.get_print_dialog_stylesheet,
                styles.get_price_dialog_stylesheet,
                styles.get_convert_dialog_stylesheet,
                styles.get_merge_dialog_stylesheet,
                styles.get_search_bar_stylesheet,
                styles.get_thumbnail_stylesheet]
    before = styles.get_theme_mode()
    try:
        styles.set_theme_mode("light")
        light = [build() for build in builders]
        styles.set_theme_mode("dark")
        dark = [build() for build in builders]
        for build, a, b in zip(builders, light, dark):
            assert a != b, "%s is the same in both themes" % build.__name__
    finally:
        styles.set_theme_mode(before)
