# -*- coding: utf-8 -*-
"""
The mouse wheel must not change print settings it happens to pass over.

Scrolling down the settings panel used to alter whatever the pointer crossed:
the paper size, the page subset, the copy count. The job that came out then
had nothing to do with what was chosen.

Design & development: Jaafer Sabah
"""
import pytest
from PyQt6.QtCore import QElapsedTimer, QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtWidgets import QApplication, QComboBox, QAbstractSpinBox, QWidget


def wheel(widget, steps=-1):
    """Send one wheel turn straight at a widget, as hovering does."""
    centre = QPointF(widget.rect().center())
    globally = QPointF(widget.mapToGlobal(widget.rect().center()))
    event = QWheelEvent(
        centre, globally,
        QPoint(0, steps * 120), QPoint(0, steps * 120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False,
    )
    QApplication.sendEvent(widget, event)
    QApplication.processEvents()


@pytest.fixture
def dialog(qapp, multipage_pdf):
    from core.pdf_operations import PDFDocument
    from ui.print_dialog import PrintDialog

    doc = PDFDocument(multipage_pdf)
    dlg = PrintDialog(doc)
    dlg.resize(1400, 940)
    dlg.show()
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 5000 and dlg.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(60):
        qapp.processEvents()
    yield qapp, dlg
    dlg._printing = False
    dlg._wait_for_threads()
    dlg.close()
    doc.close()


# ------------------------------------------------------- the reported problem
def test_the_wheel_does_not_change_the_paper_size(dialog):
    qapp, dlg = dialog
    if dlg.combo_paper.count() < 2:
        pytest.skip("this printer offers only one paper size")
    before = dlg.combo_paper.currentIndex()
    for _ in range(3):
        wheel(dlg.combo_paper)
    assert dlg.combo_paper.currentIndex() == before, \
        "the paper size changed under the pointer"


def test_the_wheel_does_not_change_the_subset(dialog):
    qapp, dlg = dialog
    dlg.combo_odd_even.setCurrentIndex(0)
    for _ in range(3):
        wheel(dlg.combo_odd_even)
    assert dlg.combo_odd_even.currentIndex() == 0


def test_the_wheel_does_not_change_the_copy_count(dialog):
    qapp, dlg = dialog
    dlg.spin_copies.setValue(2)
    for _ in range(4):
        wheel(dlg.spin_copies, steps=1)
    assert dlg.spin_copies.value() == 2


def test_the_wheel_does_not_change_the_scale(dialog):
    qapp, dlg = dialog
    dlg.radio_custom.setChecked(True)
    dlg.spin_scale.setEnabled(True)
    dlg.spin_scale.setValue(100)
    for _ in range(3):
        wheel(dlg.spin_scale, steps=1)
    assert dlg.spin_scale.value() == 100


def test_the_wheel_does_not_change_the_printer(dialog):
    qapp, dlg = dialog
    if dlg.printer_combo.count() < 2:
        pytest.skip("only one printer installed")
    before = dlg.printer_combo.currentText()
    for _ in range(3):
        wheel(dlg.printer_combo)
    assert dlg.printer_combo.currentText() == before


def test_the_wheel_does_not_change_the_duplex_setting(dialog):
    qapp, dlg = dialog
    dlg.combo_duplex.setCurrentIndex(0)
    for _ in range(3):
        wheel(dlg.combo_duplex)
    assert dlg.combo_duplex.currentIndex() == 0


def test_every_value_control_in_the_panel_is_guarded(dialog):
    """A control added later must be covered too, not just today's list."""
    _, dlg = dialog
    panel = next(w for w in dlg.findChildren(QWidget)
                 if w.objectName() == "scrollContent")

    for widget in panel.findChildren(QWidget):
        if not isinstance(widget, (QComboBox, QAbstractSpinBox)):
            continue
        if isinstance(widget, QComboBox):
            if widget.count() < 2:
                continue
            before = widget.currentIndex()
            wheel(widget)
            assert widget.currentIndex() == before, \
                "%s still answers the wheel" % (widget.objectName() or widget)
        else:
            before = widget.value()
            wheel(widget, steps=1)
            assert widget.value() == before, \
                "%s still answers the wheel" % (widget.objectName() or widget)


# ------------------------------------------------------- clicking still works
def test_the_control_can_still_be_set_by_hand(dialog):
    qapp, dlg = dialog
    dlg.combo_odd_even.setCurrentIndex(2)
    assert dlg.combo_odd_even.currentIndex() == 2
    dlg.spin_copies.setValue(6)
    assert dlg.spin_copies.value() == 6
    dlg.spin_copies.stepUp()
    assert dlg.spin_copies.value() == 7


def test_the_filter_is_kept_alive(dialog):
    """A filter that is garbage collected stops filtering."""
    _, dlg = dialog
    assert getattr(dlg, "_wheel_guard", None) is not None


# ------------------------------------------------------------- the mechanism
def test_the_guard_hands_the_turn_to_the_panel(qapp):
    """The wheel should still scroll the list it is pointing at."""
    from PyQt6.QtWidgets import QScrollArea, QVBoxLayout
    from ui.no_wheel import protect

    area = QScrollArea()
    content = QWidget()
    layout = QVBoxLayout(content)
    boxes = []
    for i in range(40):
        box = QComboBox()
        box.addItems(["a", "b", "c"])
        layout.addWidget(box)
        boxes.append(box)
    area.setWidget(content)
    area.setWidgetResizable(True)
    area.resize(300, 200)
    area.show()
    qapp.processEvents()

    guard = protect(content, area)
    assert guard is not None

    bar = area.verticalScrollBar()
    bar.setValue(0)
    qapp.processEvents()
    before_index = boxes[0].currentIndex()

    wheel(boxes[0], steps=-1)
    qapp.processEvents()

    assert boxes[0].currentIndex() == before_index, "the box took the turn"
    assert bar.value() > 0, "the panel did not scroll instead"
    area.close()
