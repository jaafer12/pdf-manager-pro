# -*- coding: utf-8 -*-
"""Quick bar, zoom control, unsaved markers, and shortcut discoverability."""
import os
import re

import pytest
from PyQt6.QtGui import QKeySequence

ARABIC = re.compile(r'[؀-ۿﭐ-﻿]')


def open_doc(qapp, window, path):
    window.open_file(path)
    for _ in range(120):
        qapp.processEvents()
    return window


# ------------------------------------------------------------------ quick bar
def test_quick_bar_hidden_until_a_document_is_open(qapp, fresh_window):
    assert fresh_window.quick_bar.isVisible() is False


def test_quick_bar_appears_with_a_document(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    assert window.quick_bar.isVisible() is True


@pytest.mark.parametrize("name", [
    "btn_quick_save", "btn_quick_undo", "btn_quick_redo",
    "btn_quick_zoom_in", "btn_quick_zoom_out",
    "btn_quick_print", "btn_quick_find",
])
def test_common_commands_have_a_button(qapp, fresh_window, name):
    """These were reachable only through menus before."""
    btn = getattr(fresh_window, name, None)
    assert btn is not None
    assert btn.toolTip(), f"{name} has no tooltip"


def test_undo_and_redo_buttons_track_history(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    assert window.btn_quick_undo.isEnabled() is False
    assert window.btn_quick_redo.isEnabled() is False

    window.pdf_doc.rotate_pages([0], 90)
    window._update_ui_state()
    assert window.btn_quick_undo.isEnabled() is True

    window.undo()
    qapp.processEvents()
    assert window.btn_quick_redo.isEnabled() is True


# ----------------------------------------------------------------- zoom box
def test_zoom_box_shows_the_current_level(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window.page_preview.set_zoom(1.0)
    window._refresh_zoom_box()
    assert window.zoom_box.currentText() == "100%"


def test_typing_a_zoom_value_applies_it(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window._apply_zoom_text("150%")
    assert round(window.page_preview._zoom * 100) == 150
    assert window.zoom_box.currentText() == "150%"


@pytest.mark.parametrize("typed,expected", [
    ("200", 200), ("200%", 200), ("x1.5", 150), ("  75 % ", 75),
])
def test_zoom_input_is_forgiving(qapp, fresh_window, multipage_pdf, typed, expected):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window._apply_zoom_text(typed)
    assert round(window.page_preview._zoom * 100) == expected


def test_nonsense_zoom_is_ignored(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window.page_preview.set_zoom(1.0)
    window._apply_zoom_text("banana")
    assert round(window.page_preview._zoom * 100) == 100


def test_zoom_in_updates_the_readout(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window.page_preview.set_zoom(1.0)
    window._refresh_zoom_box()
    window.zoom_in()
    assert window.zoom_box.currentText() != "100%"


# ------------------------------------------------------------ unsaved marker
def test_clean_document_has_no_marker(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    index = window.tab_widget.currentIndex()
    assert "●" not in window.tab_widget.tabText(index)


def test_editing_marks_the_tab(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window.pdf_doc.rotate_pages([0], 90)
    window._refresh_tab_titles()
    index = window.tab_widget.currentIndex()
    assert window.tab_widget.tabText(index).startswith("●")
    assert "unsaved" in window.tab_widget.tabToolTip(index)


def test_saving_clears_the_marker(qapp, fresh_window, tmp_path, multipage_pdf):
    import shutil
    copy = str(tmp_path / "editable.pdf")
    shutil.copy(multipage_pdf, copy)

    window = open_doc(qapp, fresh_window, copy)
    window.pdf_doc.rotate_pages([0], 90)
    window._refresh_tab_titles()
    index = window.tab_widget.currentIndex()
    assert window.tab_widget.tabText(index).startswith("●")

    window.save_file()
    qapp.processEvents()
    assert not window.tab_widget.tabText(index).startswith("●")


# --------------------------------------------------------- discoverability
@pytest.mark.parametrize("attr,keys", [
    ("merge_action", "Ctrl+M"), ("split_action", "Ctrl+E"),
    ("convert_action", "Ctrl+K"), ("rearrange_action", "Ctrl+R"),
    ("compress_action", "Ctrl+J"), ("protect_action", "Ctrl+L"),
    ("watermark_action", "Ctrl+U"), ("numbers_action", "Ctrl+H"), ("fit_width_action", "Ctrl+0"),
    ("fit_page_action", "Ctrl+9"),
])
def test_tool_shortcuts_are_registered(qapp, fresh_window, attr, keys):
    """Unregistered shortcuts worked but never showed up in the menus."""
    action = getattr(fresh_window, attr)
    assert action.shortcut() == QKeySequence(keys), \
        f"{attr} shows {action.shortcut().toString()!r}"


def test_menus_display_the_shortcut_text(qapp, fresh_window):
    action = fresh_window.merge_action
    assert action.shortcut().toString() != ""


# ------------------------------------------------------------- English only
@pytest.mark.parametrize("module", [
    "ui/main_window.py", "ui/sidebar.py", "ui/home_view.py", "ui/splash.py",
    "ui/about_dialog.py", "ui/whats_new_dialog.py", "ui/whats_new_history.py", "ui/merge_dialog.py",
    "ui/convert_dialog.py", "ui/page_numbers_dialog.py", "ui/search_bar.py", "ui/styles.py",
])
def test_no_arabic_in_the_interface(module):
    """Interface text is English only; the keyboard map lives elsewhere."""
    import io
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = io.open(os.path.join(root, module), encoding="utf-8").read()
    assert not ARABIC.search(src), f"{module} still contains Arabic characters"


def test_keyboard_map_still_covers_arabic(qapp):
    """The layout table is data, not interface text, and must survive."""
    from shortcut_fixer import ARABIC_TO_LATIN
    assert ARABIC_TO_LATIN.get("س") == "S"     # seen -> S
    assert ARABIC_TO_LATIN.get("خ") == "O"     # khah -> O
    assert len(ARABIC_TO_LATIN) >= 30
