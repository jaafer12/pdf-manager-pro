# -*- coding: utf-8 -*-
"""
Cards must always sit in a gapless sequence starting at the left edge.

With QListView's Snap movement a dragged card kept whatever grid cell it was
dropped into, so a single file could end up stranded on the far right with a
hole in front of it. Static movement makes the view re-flow instead.
"""
import os

import fitz
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QListWidget


def make_pdf(path, pages=3):
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 120), f"p{i + 1}", fontsize=20)
    doc.save(str(path))
    doc.close()
    return str(path)


@pytest.fixture
def arabic_pdf(tmp_path):
    """A real-world name: long, Arabic, right-to-left."""
    return make_pdf(tmp_path / "معجم_ألفاظ_الفقه_الجعفري.pdf", 5)


@pytest.fixture
def merge_dialog(qapp):
    from ui.merge_dialog import MergeDialog
    d = MergeDialog()
    d.resize(1000, 740)
    d.show()
    yield d
    d._stop_threads()
    d.close()


def settle(qapp, d, ms=6000):
    for loader in getattr(d, "_loaders", []) + getattr(d, "_thumb_loaders", []):
        loader.wait(ms)
    for _ in range(120):
        qapp.processEvents()


# ------------------------------------------------------------------ movement
@pytest.mark.parametrize("module,cls", [
    ("ui.merge_dialog", "FileTray"),
    ("ui.convert_dialog", "DropTray"),
    ("ui.thumbnail_view", "ThumbnailView"),
])
def test_trays_use_static_movement(qapp, module, cls):
    """Snap would let a dropped card keep an arbitrary grid cell."""
    mod = __import__(module, fromlist=[cls])
    widget = getattr(mod, cls)()
    try:
        assert widget.movement() == QListWidget.Movement.Static
    finally:
        widget.deleteLater()


# ------------------------------------------------------------------ placement
def test_single_card_sits_at_the_left(qapp, merge_dialog, arabic_pdf):
    merge_dialog.add_files([arabic_pdf])
    settle(qapp, merge_dialog)

    tray = merge_dialog.tray
    rect = tray.visualItemRect(tray.item(0))
    assert rect.x() < tray.viewport().width() // 3, (
        f"card stranded at x={rect.x()} of {tray.viewport().width()}")


def test_cards_are_laid_out_without_gaps(qapp, merge_dialog, tmp_path):
    paths = [make_pdf(tmp_path / f"file{i}.pdf") for i in range(4)]
    merge_dialog.add_files(paths)
    settle(qapp, merge_dialog)

    tray = merge_dialog.tray
    xs = [tray.visualItemRect(tray.item(i)).x() for i in range(tray.count())]
    # Left to right, evenly stepped, starting near the left edge.
    assert xs == sorted(xs)
    assert xs[0] < 40
    steps = {xs[i + 1] - xs[i] for i in range(len(xs) - 1)}
    assert len(steps) == 1, f"uneven spacing: {xs}"


def test_arabic_name_is_readable_on_the_card(qapp, merge_dialog, arabic_pdf):
    """The label must keep the name, not collapse it to an ellipsis."""
    merge_dialog.add_files([arabic_pdf])
    settle(qapp, merge_dialog)

    item = merge_dialog.tray.item(0)
    first_line = item.text().splitlines()[0]
    assert first_line.strip(), "card lost its label"
    # Either the whole name, or an elision that still shows real characters.
    assert len(first_line.replace("…", "").strip()) >= 6
    assert "5 pages" in item.text()


def test_tooltip_always_carries_the_full_path(qapp, merge_dialog, arabic_pdf):
    merge_dialog.add_files([arabic_pdf])
    settle(qapp, merge_dialog)
    assert arabic_pdf in merge_dialog.tray.item(0).toolTip()


# ------------------------------------------------------------------ reorder
def test_reordering_still_works_after_the_change(qapp, merge_dialog, tmp_path):
    paths = [make_pdf(tmp_path / f"r{i}.pdf") for i in range(3)]
    merge_dialog.add_files(paths)
    settle(qapp, merge_dialog)

    merge_dialog.tray.item(2).setSelected(True)
    merge_dialog.move_selected(-1)
    assert [os.path.basename(p) for p in merge_dialog.paths()] == \
        ["r0.pdf", "r2.pdf", "r1.pdf"]


def test_layout_direction_stays_left_to_right(qapp, merge_dialog, arabic_pdf):
    """An Arabic file name must not flip the whole tray."""
    merge_dialog.add_files([arabic_pdf])
    settle(qapp, merge_dialog)
    assert merge_dialog.tray.layoutDirection() == Qt.LayoutDirection.LeftToRight
