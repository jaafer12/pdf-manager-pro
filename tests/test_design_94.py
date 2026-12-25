# -*- coding: utf-8 -*-
"""
The redesign of 9.4: every window in one style, and What's New by version.

Design & development: Jaafer Sabah
"""
import os
import re

import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import QAbstractSpinBox, QLabel, QLineEdit, QPushButton

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def settle(qapp, ms=120):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


@pytest.fixture
def pdf(tmp_path):
    path = str(tmp_path / "Annual Report.pdf")
    doc = fitz.open()
    for i in range(6):
        doc.new_page().insert_text((72, 100), "Page %d" % (i + 1))
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def opened(qapp):
    """Shows a window with the program's own style sheet, and closes it."""
    from ui.styles import get_main_stylesheet
    before = qapp.styleSheet()
    qapp.setStyleSheet(get_main_stylesheet())
    windows = []

    def show(window, smallest=False):
        windows.append(window)
        if smallest:
            window.resize(window.minimumSize())
        window.show()
        settle(qapp)
        return window

    yield show
    for window in windows:
        for stop in ("_stop_threads", "_stop_drawing"):
            if hasattr(window, stop):
                getattr(window, stop)()
        window.close()
    qapp.setStyleSheet(before)


def make(name, pdf):
    if name == "merge":
        from ui.merge_dialog import MergeDialog
        return MergeDialog(None, [pdf])
    if name == "convert":
        from ui.convert_dialog import ConvertDialog
        return ConvertDialog(None, [pdf], "pdf2img")
    if name == "split":
        from ui.split_dialog import SplitDialog
        return SplitDialog(pdf, 6)
    if name == "watermark":
        from ui.watermark_dialog import WatermarkDialog
        return WatermarkDialog(pdf, 6)
    if name == "numbers":
        from ui.page_numbers_dialog import PageNumbersDialog
        return PageNumbersDialog(pdf, 6)
    if name == "protect":
        from ui.password_dialog import PasswordDialog
        return PasswordDialog(pdf)
    if name == "compress":
        from ui.compress_dialog import CompressDialog
        return CompressDialog(pdf, 6)
    if name == "about":
        from ui.about_dialog import AboutDialog
        return AboutDialog()
    if name == "picker":
        from ui.page_picker import PagePicker
        return PagePicker(pdf, 6)
    from ui.whats_new_dialog import WhatsNewDialog
    return WhatsNewDialog()


WINDOWS = ["merge", "convert", "split", "watermark", "numbers", "protect",
           "compress", "about", "picker", "news"]


@pytest.mark.parametrize("name", WINDOWS)
def test_nothing_is_cut_off_at_the_smallest_size(qapp, opened, pdf, name):
    window = opened(make(name, pdf), smallest=True)
    for button in window.findChildren(QPushButton):
        if not button.isVisible() or not button.text().strip():
            continue
        assert button.height() >= QFontMetrics(button.font()).height() + 4, (
            name, button.text())
    for box in window.findChildren(QLineEdit):
        if box.isVisible() and not isinstance(box.parent(), QAbstractSpinBox):
            assert box.height() >= 28, (name, box.placeholderText())


@pytest.mark.parametrize("name", WINDOWS)
def test_enter_presses_the_main_button_in_the_corner(qapp, opened, pdf, name):
    window = opened(make(name, pdf))
    settle(qapp, 200)
    lit = [b for b in window.findChildren(QPushButton) if b.isDefault()]
    assert len(lit) == 1, name
    corner = lit[0].mapTo(window, lit[0].rect().bottomRight())
    assert window.width() - corner.x() < 40, (name, lit[0].text())
    assert window.height() - corner.y() < 40, (name, lit[0].text())


# ================================================== Protect
def test_protect_says_when_the_two_passwords_differ(qapp, opened, pdf):
    window = opened(make("protect", pdf))
    window.user_pwd.setText("abc")
    window.confirm_pwd.setText("abd")
    assert "differ" in window.lbl_match.text()
    window.confirm_pwd.setText("abc")
    assert window.lbl_match.text() == ""


def test_protect_shows_only_the_button_that_applies(qapp, opened, pdf):
    window = opened(make("protect", pdf))
    assert window.btn_protect.isVisible() and not window.btn_remove.isVisible()
    window.btn_take_off.click()
    assert window.btn_remove.isVisible() and not window.btn_protect.isVisible()
    assert window.current_pwd.isVisible()


def test_protect_opens_on_a_file_that_is_still_locked(qapp, opened, tmp_path):
    path = str(tmp_path / "locked.pdf")
    doc = fitz.open()
    doc.new_page()
    doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="x")
    doc.close()
    window = opened(make("protect", path))
    assert not any("None" in l.text() for l in window.findChildren(QLabel))


# ================================================== Merge and the picker
def test_a_merge_card_shows_the_name_and_the_pages(qapp, opened, pdf):
    window = opened(make("merge", pdf))
    settle(qapp, 600)
    item = window.tray.item(0)
    assert "6 pages" in item.text()
    card = window.tray.visualItemRect(item)
    lines = item.text().count("\n") + 1
    needed = (window.tray.iconSize().height()
              + lines * QFontMetrics(window.tray.font()).height())
    # The style sheet pads the card by up to 40 of its height.
    assert card.height() >= needed + 40


def test_a_page_left_out_looks_different(qapp, opened, pdf):
    window = opened(make("picker", pdf))
    settle(qapp, 300)

    def corner(index):
        rect = window.pages.visualItemRect(window.pages.item(index))
        picture = window.pages.viewport().grab().toImage()
        scale = picture.devicePixelRatio()
        return picture.pixelColor(int((rect.right() - 13) * scale),
                                  int((rect.top() + 12) * scale)).name()
    window._set_all(lambda i: i != 1)
    settle(qapp)
    from ui.theme import get_current_theme
    assert corner(0).upper() == get_current_theme()["PRIMARY_FILL"].upper()
    assert corner(1) != corner(0)


# ================================================== Compress
def test_compress_answers_with_the_card_that_is_lit(qapp, opened, pdf):
    window = opened(make("compress", pdf))
    assert window.level() == "balanced"
    window.cards["smallest"].click()
    assert window.level() == "smallest"


# ================================================== About
def test_about_names_the_designer_once_and_covers_nothing(qapp, opened, pdf):
    window = opened(make("about", pdf))
    labels = [l for l in window.findChildren(QLabel) if l.isVisible()]
    assert sum("Jaafer" in l.text() for l in labels) == 0    # it is in the picture
    for a in labels:
        for b in labels:
            if a is not b:
                assert not a.geometry().intersects(b.geometry())


# ================================================== What's New
def test_the_newest_version_listed_is_this_one():
    from ui.whats_new_history import RELEASES
    with open(os.path.join(ROOT, "version.txt")) as f:
        assert RELEASES[0][0] == f.read().strip()


def test_every_version_is_listed_once_in_order_and_says_something():
    from ui.whats_new_history import BETTER, FIXED, NEW, RELEASES
    numbers = [tuple(map(int, r[0].split("."))) for r in RELEASES]
    assert numbers == sorted(set(numbers), reverse=True)
    dates = [r[1] for r in RELEASES]
    assert dates == sorted(dates, reverse=True)
    for version, date, about, changes in RELEASES:
        assert re.fullmatch(r"\d{4}-\d\d-\d\d", date), version
        assert about and changes, version
        for kind, title, text in changes:
            assert kind in (NEW, BETTER, FIXED) and title and text, version


def test_choosing_a_version_shows_what_it_brought(qapp, opened, pdf):
    from ui.whats_new_history import RELEASES
    window = opened(make("news", pdf))
    for row in (0, 7, len(RELEASES) - 1):
        window.versions.setCurrentRow(row)
        settle(qapp, 30)
        page = window.scroll.widget()
        shown = [l.text() for l in page.findChildren(QLabel)]
        assert any("Version " + RELEASES[row][0] in s for s in shown)
        for _kind, title, text in RELEASES[row][3]:
            assert title in shown and text in shown
        # Every line has the height its words need.
        for label in page.findChildren(QLabel):
            assert label.height() >= label.heightForWidth(label.width()) - 1, (
                label.text())
