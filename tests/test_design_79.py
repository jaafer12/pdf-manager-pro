# -*- coding: utf-8 -*-
"""
The 7.9 design changes, each held to what it was for.

  * a selected page keeps its own picture instead of turning blue
  * every sidebar tool is on screen with a document open
  * the home screen lists recent files as cards and the tools only once
  * Merge's move buttons are named for the way the cards move
  * the print window names the paper once, and shows the pages to print
    without scrolling
  * Split says what it will make before it makes it
  * Watermark's preview is what the file gets

Design & development: Jaafer Sabah
"""
import os

import fitz
import pytest
from PyQt6.QtCore import QPoint, QSize, Qt
from PyQt6.QtGui import QIcon, QImage, QPixmap, QColor
from PyQt6.QtWidgets import QPushButton, QScrollArea


def settle(qapp, rounds=60):
    for _ in range(rounds):
        qapp.processEvents()


def wait_until(qapp, condition, seconds=10.0):
    """Pump events until condition() holds; the recent cards are read on
    threads of their own and fill in a moment after they appear."""
    import time
    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def make_pdf(path, pages, title="Report"):
    doc = fitz.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((72, 90), "%s page %d" % (title, i + 1), fontsize=20)
        page.draw_rect(fitz.Rect(60, 120, 530, 700), color=(0, 0, 0.6))
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def six_pages(tmp_path):
    return make_pdf(str(tmp_path / "Annual Report.pdf"), 6, "Annual Report")


def mean_difference(a: QImage, b: QImage):
    """Average difference per channel, 0-255, over the area both cover."""
    a = a.convertToFormat(QImage.Format.Format_RGB888)
    b = b.convertToFormat(QImage.Format.Format_RGB888)
    w, h = min(a.width(), b.width()), min(a.height(), b.height())
    total = 0
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            ca, cb = a.pixelColor(x, y), b.pixelColor(x, y)
            total += (abs(ca.red() - cb.red()) + abs(ca.green() - cb.green())
                      + abs(ca.blue() - cb.blue()))
    return total / (3.0 * ((w + 1) // 2) * ((h + 1) // 2))


# =================================================== the selected page
def a_page_picture():
    image = QImage(80, 110, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    for y in range(20, 90, 8):
        for x in range(10, 70):
            image.setPixelColor(x, y, QColor("black"))
    return QPixmap.fromImage(image)


def test_a_plain_icon_is_washed_blue_when_selected(qapp):
    """What happened before: Qt tints the selected copy of a plain icon."""
    pixmap = a_page_picture()
    icon = QIcon(pixmap)
    normal = icon.pixmap(QSize(80, 110), QIcon.Mode.Normal).toImage()
    selected = icon.pixmap(QSize(80, 110), QIcon.Mode.Selected).toImage()
    assert mean_difference(normal, selected) > 5


def test_a_selected_page_keeps_its_own_picture(qapp):
    from ui.thumbnail_view import page_icon
    icon = page_icon(a_page_picture())
    normal = icon.pixmap(QSize(80, 110), QIcon.Mode.Normal).toImage()
    selected = icon.pixmap(QSize(80, 110), QIcon.Mode.Selected).toImage()
    assert mean_difference(normal, selected) == 0


def test_every_page_list_uses_the_steady_icon():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for module in ("ui/window_thumbnails.py", "ui/thumbnail_view.py",
                   "ui/rearrange_dialog.py", "ui/merge_dialog.py",
                   "ui/convert_dialog.py"):
        with open(os.path.join(root, module), encoding="utf-8") as f:
            source = f.read()
        assert "page_icon(" in source, module
        assert "QIcon(pixmap)" not in source.replace("QIcon(pixmap)\n    icon.addPixmap", ""), module


# ============================================================ sidebar
@pytest.mark.parametrize("size", [(1440, 900), (1150, 720)])
def test_every_sidebar_tool_is_on_screen_with_a_document_open(
        qapp, fresh_window, six_pages, size):
    """At 46 px a row, Print was below the edge with a file open."""
    window = fresh_window
    window.open_file(six_pages)
    settle(qapp, 200)
    assert window.sidebar._nav_buttons["document"].isVisible()
    window.resize(*size)
    window.show()
    settle(qapp, 100)
    area = window.sidebar.findChild(QScrollArea)
    assert area.verticalScrollBar().maximum() == 0, (
        "the sidebar needs %d px more at %dx%d"
        % (area.verticalScrollBar().maximum(), size[0], size[1]))


# =============================================================== home
@pytest.fixture
def home(qapp):
    from ui.home_view import HomeView
    view = HomeView()
    view.resize(1200, 800)
    view.show()
    settle(qapp)
    yield view
    view.close()


def test_the_tools_are_not_repeated_on_the_home_screen(home):
    """They were listed three times: sidebar, Quick Actions, Popular Tools."""
    words = [b.text().strip() for b in home.findChildren(QPushButton)]
    for tool in ("Merge", "Split", "Compress", "Convert", "Protect",
                 "Watermark", "Merge PDF", "Split PDF"):
        assert tool not in words, tool


def test_the_title_is_plain_text(home):
    assert all(ord(ch) < 0x2000 for ch in home.title.text())


def test_recent_files_are_cards_with_their_first_page(qapp, home, tmp_path,
                                                      six_pages):
    other = make_pdf(str(tmp_path / "Invoice.pdf"), 1, "Invoice")
    missing = str(tmp_path / "gone.pdf")
    home.set_recent_files([six_pages, other, missing], pinned=[other])
    cards = home._recent_cards
    assert wait_until(qapp, lambda: all(c._meta.text() for c in cards))
    assert len(cards) == 3
    assert all(card.height() > 150 for card in cards), \
        "a card is a thin strip: %s" % [c.height() for c in cards]
    assert cards[0]._meta.text().startswith("6 pages")
    assert cards[1]._meta.text().startswith("1 page ")
    assert cards[2]._meta.text() == "Not found"
    assert cards[0]._cover.property("filled") == "true"
    assert cards[2]._cover.property("filled") != "true"
    # the pinned file carries its star
    stars = [len(c.findChildren(type(c._meta))) for c in cards]
    assert stars[1] == stars[0] + 1


def test_the_cards_fill_the_row(qapp, home, tmp_path):
    paths = [make_pdf(str(tmp_path / ("f%d.pdf" % i)), 1) for i in range(8)]
    home.set_recent_files(paths)
    settle(qapp)
    rows = {home.recent_grid.getItemPosition(
        home.recent_grid.indexOf(card))[0] for card in home._recent_cards}
    assert len(rows) <= 2, "8 cards took %d rows at 1200 px" % len(rows)


def test_nothing_recent_says_so(qapp, home):
    home.set_recent_files([])
    settle(qapp)
    assert home.recent_empty.isVisible()
    assert not home.btn_clear_recent.isVisible()



def test_a_hidden_home_screen_draws_nothing_until_shown(qapp, tmp_path):
    """Opening a file must not draw eight first pages behind the document."""
    from ui.home_view import HomeView
    paths = [make_pdf(str(tmp_path / ("h%d.pdf" % i)), 1) for i in range(3)]
    view = HomeView()
    try:
        view.set_recent_files(paths)
        settle(qapp)
        assert view._recent_cards == []
        view.resize(1200, 800)
        view.show()
        settle(qapp)
        assert len(view._recent_cards) == 3
        assert wait_until(qapp, lambda: all(
            c._cover.property("filled") == "true" for c in view._recent_cards))
    finally:
        view.close()


# ============================================ recent files that are away
def test_a_slow_file_does_not_hold_the_home_screen(qapp, home, tmp_path,
                                                   monkeypatch):
    """A file on a switched-off computer took 48 s to answer "exists?"."""
    import time
    import ui.home_view as hv
    fast = make_pdf(str(tmp_path / "here.pdf"), 2)
    slow = r"\\sleeping-server\share\Old.pdf"
    real = hv.read_card

    def read(path, *sharpness):
        if path == slow:
            time.sleep(5)
        return real(path, *sharpness)

    monkeypatch.setattr(hv, "read_card", read)
    started = time.time()
    home.set_recent_files([slow, fast])
    settle(qapp)
    assert time.time() - started < 2.5, "the window waited for the slow file"
    cards = home._recent_cards
    assert wait_until(qapp, lambda: cards[1]._meta.text().startswith("2 pages"),
                      seconds=4.0), "the reachable file waited behind it"
    assert wait_until(qapp, lambda: cards[0]._meta.text() == "Not found",
                      seconds=10.0)


def test_answers_for_old_cards_are_ignored(qapp, home, tmp_path):
    first = make_pdf(str(tmp_path / "one.pdf"), 1)
    home.set_recent_files([first])
    stale = home._generation
    home.set_recent_files([first])
    card = home._recent_cards[0]
    home._on_card_read(stale, first, False, "", None, None)
    assert card._meta.text() != "Not found"


def test_files_that_are_away_stay_in_the_list(qapp, fresh_window, tmp_path):
    """An unplugged USB stick's files used to drop out of the list for good."""
    from core import app_settings
    away = r"Z:\Invoices\March.pdf"
    here = make_pdf(str(tmp_path / "here.pdf"), 1)
    store = app_settings.settings()
    before = store.value("recent_files", [])
    try:
        store.setValue("recent_files", [away])
        fresh_window._recent_files = fresh_window._load_recent()
        assert away in fresh_window._recent_files
        fresh_window._push_recent(here)
        saved = store.value("recent_files", [])
        assert away in saved and here in saved
    finally:
        store.setValue("recent_files", before)
        fresh_window._recent_files = fresh_window._load_recent()

def test_when_a_file_was_changed(tmp_path):
    import datetime
    from ui.home_view import when_changed
    path = make_pdf(str(tmp_path / "a.pdf"), 1)
    today = datetime.date.today()
    assert when_changed(path, today) == "Today"
    assert when_changed(path, today + datetime.timedelta(days=1)) == "Yesterday"
    assert when_changed(path, today + datetime.timedelta(days=3)) == "3 days ago"
    assert when_changed(str(tmp_path / "none.pdf")) == ""


# ============================================================== merge
def test_the_move_buttons_go_the_way_their_arrows_point(qapp):
    from ui.merge_dialog import MergeDialog
    dialog = MergeDialog()
    try:
        assert dialog.btn_up.text().strip() == "Move Left"
        assert dialog.btn_up.property("iconName") == "chevron_left"
        assert dialog.btn_down.text().strip() == "Move Right"
        assert dialog.btn_down.property("iconName") == "chevron"
    finally:
        dialog.close()


# ============================================================== print
@pytest.fixture
def print_dialog(qapp, six_pages):
    from PyQt6.QtCore import QElapsedTimer
    from core.pdf_operations import PDFDocument
    from ui.print_dialog import PrintDialog
    dlg = PrintDialog(PDFDocument(six_pages))
    dlg.show()
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 5000 and dlg.printer_combo.count() == 0:
        qapp.processEvents()
    settle(qapp, 100)
    yield dlg
    dlg._wait_for_threads()
    dlg.close()


def test_the_paper_is_named_the_way_the_preview_names_it(print_dialog):
    from PyQt6.QtGui import QPageSize
    dlg = print_dialog
    if dlg.combo_paper.count() == 0:
        pytest.skip("no printer with paper sizes")
    for i in range(dlg.combo_paper.count()):
        text = dlg.combo_paper.itemText(i)
        assert " in;" not in text and "(8." not in text, text
    a4 = dlg._paper_label(QPageSize(QPageSize.PageSizeId.A4))
    assert a4 == "A4  ·  210 × 297 mm"
    tip = dlg.combo_paper.itemData(0, Qt.ItemDataRole.ToolTipRole)
    assert tip == dlg._paper_sizes[0].name()


def test_the_pages_to_print_are_seen_without_scrolling(qapp, print_dialog):
    """The range box and odd/even choice sat just below the edge.

    Pages to Print now comes straight after Paper, so it is in sight even at
    the old 720 px height; at the new 800 px the copies are too.
    """
    dlg = print_dialog
    area = next(a for a in dlg.findChildren(QScrollArea)
                if a.widget() and a.widget().objectName() == "scrollContent")
    view = area.viewport()

    def bottom(widget):
        return widget.mapTo(view, QPoint(0, widget.height())).y()

    assert bottom(dlg.radio_all) < bottom(dlg.spin_copies),         "Pages to Print should come before Copies & Options"
    for height, widgets in (
            (720, (dlg.radio_all, dlg.line_pages, dlg.combo_odd_even)),
            (800, (dlg.radio_all, dlg.line_pages, dlg.combo_odd_even,
                   dlg.spin_copies, dlg.chk_collate))):
        dlg.resize(1050, height)
        settle(qapp)
        for widget in widgets:
            assert bottom(widget) <= view.height(), (
                "%s is below the edge at %d px"
                % (widget.objectName() or widget.text() or type(widget).__name__,
                   height))

def test_the_first_sheet_mark_says_what_it_is(print_dialog):
    assert print_dialog.chk_first_mark.text() == "Mark the first sheet"


# ============================================================== split
def test_the_plan_matches_what_split_writes(tmp_path, six_pages):
    from core.pdf_operations import split_pdf
    from ui.split_dialog import planned_files
    for ranges, mode in ((None, "each"), ("1-2, 3, 4-6", "range")):
        out = tmp_path / mode
        written = split_pdf(six_pages, str(out), mode=mode, ranges=ranges)
        assert [os.path.basename(p) for p in written] == \
            planned_files(six_pages, 6, ranges)


def test_split_says_what_it_will_make(qapp, six_pages):
    from ui.split_dialog import SplitDialog
    dlg = SplitDialog(six_pages, 6)
    try:
        assert dlg.btn_split.text() == "Split into 6 files"
        assert dlg.summary.text().startswith("6 files will be created")
        assert dlg.out_path.text().endswith("Annual Report (split)")

        dlg.radio_range.click()
        assert dlg.range_input.isVisibleTo(dlg)
        dlg.range_input.setText("1-2, 3-9")
        assert not dlg.btn_split.isEnabled()
        assert dlg.summary.property("state") == "bad"

        dlg.range_input.setText("1-2, 3-6,")   # a stray comma is no problem
        assert dlg.btn_split.isEnabled()
        assert dlg.btn_split.text() == "Split into 2 files"
        assert dlg.summary.property("state") == "ok"

        dlg.radio_each.click()
        assert not dlg.range_input.isVisibleTo(dlg)
        assert dlg.btn_split.text() == "Split into 6 files"
    finally:
        dlg.close()


def test_split_asks_before_replacing_files(qapp, tmp_path, six_pages,
                                           monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    from ui.split_dialog import SplitDialog
    out = tmp_path / "out"
    out.mkdir()
    (out / "Annual Report_page_3.pdf").write_bytes(b"keep me")
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: asked.append(a)
                        or QMessageBox.StandardButton.No)
    dlg = SplitDialog(six_pages, 6)
    try:
        dlg.out_path.setText(str(out))
        dlg.split_file()
        settle(qapp)
        assert asked, "it did not ask"
        assert (out / "Annual Report_page_3.pdf").read_bytes() == b"keep me"
        assert not (out / "Annual Report_page_1.pdf").exists()
    finally:
        dlg.close()


# ========================================================== watermark
# Where the red ink is, compared as sets of pixels: the page itself is the
# same in both pictures, so an average over it would hide the watermark.
def ink(image):
    image = image.convertToFormat(QImage.Format.Format_RGB888)
    found = set()
    for y in range(image.height()):
        for x in range(image.width()):
            c = image.pixelColor(x, y)
            if c.red() - max(c.green(), c.blue()) > 25:
                found.add((x, y))
    return found


def overlap(a, b):
    return len(a & b) / float(max(1, len(a | b)))


def page_size(path):
    with fitz.open(path) as doc:
        return doc[0].rect.width, doc[0].rect.height


def test_the_text_preview_is_what_the_file_gets(qapp, tmp_path, six_pages):
    """Drawn by the same code as the file; checked against the file itself."""
    from core.watermark import add_text_watermark, text_watermark_image
    from ui.tool_parts import render_page
    from ui.watermark_dialog import draw_preview, PREVIEW_WIDTH

    out = str(tmp_path / "marked.pdf")
    colour, size, opacity, angle = (220, 38, 38), 60, 0.8, 30
    add_text_watermark(six_pages, out, "DRAFT", font_size=size,
                       opacity=opacity, angle=angle, color=colour)
    in_file = ink(render_page(out, 0, PREVIEW_WIDTH))
    if len(in_file) < 200:
        pytest.skip("this Qt platform has no fonts to draw the text with")

    w, h = page_size(six_pages)
    blank = render_page(six_pages, 0, PREVIEW_WIDTH)

    def preview(a):
        mark = text_watermark_image("DRAFT", size, colour, opacity, a, w, h)
        return draw_preview(blank, w, h, mark).toImage()

    same = overlap(ink(preview(angle)), in_file)
    other = overlap(ink(preview(angle + 60)), in_file)
    assert same > 0.7, "the preview's watermark overlaps the file's by %.2f" % same
    assert other < 0.3, "the check cannot tell angles apart (%.2f)" % other


@pytest.mark.parametrize("position", ["Center", "Top Right", "Bottom Left"])
def test_the_picture_preview_is_what_the_file_gets(qapp, tmp_path, six_pages,
                                                   position):
    from core.watermark import add_image_watermark, image_watermark_rect
    from ui.tool_parts import render_page
    from ui.watermark_dialog import draw_preview, PREVIEW_WIDTH

    logo = str(tmp_path / "logo.png")
    picture = QImage(300, 120, QImage.Format.Format_ARGB32)
    picture.fill(QColor(220, 38, 38))
    picture.save(logo)

    out = str(tmp_path / "marked.pdf")
    add_image_watermark(six_pages, out, logo, opacity=0.7, position=position,
                        scale=0.4)
    in_file = ink(render_page(out, 0, PREVIEW_WIDTH))
    assert len(in_file) > 500

    w, h = page_size(six_pages)
    blank = render_page(six_pages, 0, PREVIEW_WIDTH)
    rect = image_watermark_rect(w, h, 300, 120, position, 0.4)
    shown = ink(draw_preview(blank, w, h, (picture, rect), 0.7).toImage())
    assert overlap(shown, in_file) > 0.85, overlap(shown, in_file)

def test_the_watermark_window_draws_a_preview(qapp, six_pages):
    from ui.watermark_dialog import WatermarkDialog
    dlg = WatermarkDialog(six_pages, 6)
    try:
        dlg.show()
        dlg.t1_text.setText("CONFIDENTIAL")
        dlg.update_preview()
        assert not dlg.preview.pixmap().isNull()
        assert dlg.preview_caption.text() == "Page 1 of 6"

        dlg.radio_range.click()
        dlg.range_input.setText("4-6")
        dlg.update_preview()
        assert dlg.preview_caption.text() == "Page 4 of 6"
        assert dlg.out_path.text().endswith("Annual Report (watermarked).pdf")
    finally:
        dlg.close()


def test_colours_and_angles(qapp, six_pages):
    from ui.watermark_dialog import WatermarkDialog, SWATCHES
    dlg = WatermarkDialog(six_pages, 6)
    try:
        red = dict(SWATCHES)["Red"]
        dlg.swatches[1].click()
        assert dlg.current_color == red
        assert dlg.swatches[1].isChecked()

        dlg.angle_group.button(90).click()
        assert dlg.t1_angle.value() == 90
        dlg.t1_angle.setValue(17)          # typed: no preset lights up
        assert not any(b.isChecked() for b in dlg.angle_group.buttons())
        dlg.t1_angle.setValue(30)
        assert dlg.angle_group.button(30).isChecked()
    finally:
        dlg.close()


def test_closing_waits_for_the_writer(qapp, six_pages):
    """A running thread destroyed with its window ends the whole program."""
    from ui.watermark_dialog import WatermarkDialog
    dlg = WatermarkDialog(six_pages, 6)
    waited = []

    class Running:
        def isRunning(self):
            return True

        def wait(self):
            waited.append(True)

    dlg.worker = Running()
    dlg.reject()
    assert waited == [True]
