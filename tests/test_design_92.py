# -*- coding: utf-8 -*-
"""
What the design review of 9.1 found, measured on the screenshots of every
window in both themes:

  * Drop-down lists had no arrow, so the printer and paper lists looked like
    boxes to type in; a ticked box was a plain purple square with no tick.
  * Hint text was 2.4:1 against its background (4.5:1 is the floor), white
    on the purple buttons of the dark theme 3.3:1, the price green 3.3:1.
  * "Page 1 / 6" was shown twice in one strip of the main window.
  * The empty Convert and Merge windows were a large empty box with a small
    grey line under it.

Design & development: Jaafer Sabah
"""
import os

import pytest


def luminance(colour):
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
                for c in channels]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


@pytest.fixture(params=["LIGHT_THEME", "DARK_THEME"])
def palette(request):
    from ui import theme
    return getattr(theme, request.param)


@pytest.mark.parametrize("text", ["TEXT_PRIMARY", "TEXT_SECONDARY",
                                  "TEXT_MUTED"])
@pytest.mark.parametrize("ground", ["SURFACE_COLOR", "SURFACE_ALT", "BG_DARK"])
def test_text_is_readable_on_every_surface(palette, text, ground):
    assert contrast(palette[text], palette[ground]) >= 4.5, \
        "%s on %s: %.2f:1" % (text, ground,
                              contrast(palette[text], palette[ground]))


def test_hints_are_still_quieter_than_the_text(palette):
    assert luminance(palette["TEXT_MUTED"]) != \
        luminance(palette["TEXT_SECONDARY"])


@pytest.mark.parametrize("fill", ["PRIMARY_FILL", "PRIMARY_FILL_HOVER"])
def test_white_on_a_filled_button_is_readable(palette, fill):
    assert contrast("#FFFFFF", palette[fill]) >= 4.5


def test_the_price_green_is_readable_on_white():
    from ui import theme
    assert contrast(theme.LIGHT_THEME["SUCCESS"], "#FFFFFF") >= 4.5


def test_no_white_text_is_left_on_the_light_accent():
    """Buttons are filled with PRIMARY_FILL, never the accent itself."""
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for name in ("styles.py", "styles_dialogs.py"):
        with open(os.path.join(root, "ui", name), encoding="utf-8") as f:
            text = f.read()
        assert not re.search(r"background(-color)?: \{t\['PRIMARY_COLOR'\]\}",
                             text), name


# ============================================================ the marks
def test_lists_have_an_arrow_and_boxes_a_tick(qapp):
    import ui.styles as styles
    sheet = styles.get_main_stylesheet()
    for rule in ("QComboBox::down-arrow", "QCheckBox::indicator:checked",
                 "QRadioButton::indicator:checked"):
        at = sheet.find(rule + " { image:")
        assert at >= 0, "no image for " + rule
        path = sheet[at:].split('url("', 1)[1].split('")', 1)[0]
        assert os.path.exists(path), path


def test_a_mark_is_drawn_once_per_colour(qapp):
    from ui.icons import mark_file
    first = mark_file("tick", "#FFFFFF")
    stamp = os.path.getmtime(first)
    assert mark_file("tick", "#FFFFFF") == first
    assert os.path.getmtime(first) == stamp
    assert mark_file("tick", "#000000") != first


# ====================================================== the main window
def test_the_page_is_not_counted_twice(qapp, fresh_window, sample_pdf):
    window = fresh_window
    window.open_file(sample_pdf)
    for _ in range(200):
        qapp.processEvents()
    assert window.page_nav.isVisible()
    assert not window.page_counter_label.isVisible()
    assert window.page_counter_label.text().startswith("Page 1 /")


def test_with_nothing_open_the_strip_says_so(qapp, fresh_window):
    window = fresh_window
    window._update_page_counter()
    assert window.page_counter_label.text() == "No file open"
    assert not window.page_counter_label.isHidden()


# ======================================================= the empty trays
@pytest.mark.parametrize("module, cls, kwargs", [
    ("ui.convert_dialog", "ConvertDialog", {"mode": "img2pdf"}),
    ("ui.merge_dialog", "MergeDialog", {}),
])
def test_an_empty_tray_says_what_to_do_in_the_middle(qapp, module, cls, kwargs):
    import importlib
    from PyQt6.QtGui import QImage
    dialog = getattr(importlib.import_module(module), cls)(**kwargs)
    dialog.resize(900, 700)
    dialog.show()
    try:
        for _ in range(30):
            qapp.processEvents()
        tray = dialog.tray
        assert tray.count() == 0
        assert "Add Files" in tray.empty_text
        assert not dialog.hint.isVisible(), "the old line under the box"
        picture = tray.viewport().grab().toImage().convertToFormat(
            QImage.Format.Format_RGB32)
        middle = picture.copy(picture.width() // 3, picture.height() // 3,
                              picture.width() // 3, picture.height() // 3)
        colours = {middle.pixel(x, y) for x in range(0, middle.width(), 3)
                   for y in range(0, middle.height(), 3)}
        assert len(colours) > 4, "nothing is drawn in the middle of the tray"
    finally:
        dialog._stop_threads()
        dialog.close()
