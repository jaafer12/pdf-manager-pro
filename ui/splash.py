# -*- coding: utf-8 -*-
"""
Startup screen shown while the main window is being built.

Credits the author of the program.
"""

from PyQt6.QtWidgets import QWidget, QApplication
from PyQt6.QtCore import Qt, QRectF, QTimer
from PyQt6.QtGui import (
    QPixmap, QPainter, QColor, QLinearGradient, QBrush, QPen, QFont,
    QPainterPath,
)

DESIGNER_ROLE = "Designed & developed by"
DESIGNER_NAME = "Jaafer Sabah"

from version import APP_VERSION

W, H = 560, 320


def _render(app_name="PDF Manager Pro", version=APP_VERSION, message="",
            corner=18):
    dpr = 1.0
    try:
        screen = QApplication.primaryScreen()
        if screen:
            dpr = screen.devicePixelRatio()
    except Exception:
        pass

    pm = QPixmap(int(W * dpr), int(H * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

    card = QRectF(0, 0, W, H)

    # Rounded gradient background
    path = QPainterPath()
    path.addRoundedRect(card, corner, corner)
    p.setClipPath(path)

    grad = QLinearGradient(0, 0, W, H)
    grad.setColorAt(0.0, QColor("#5B48E8"))
    grad.setColorAt(0.55, QColor("#6D5BF7"))
    grad.setColorAt(1.0, QColor("#8B7BFF"))
    p.fillRect(card, QBrush(grad))

    # Soft decorative circles
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 22))
    p.drawEllipse(QRectF(-70, -90, 240, 240))
    p.drawEllipse(QRectF(W - 130, H - 120, 210, 210))
    p.setBrush(QColor(255, 255, 255, 14))
    p.drawEllipse(QRectF(W - 210, -70, 150, 150))

    # Document mark
    doc = QRectF(48, 92, 84, 106)
    p.setBrush(QColor(255, 255, 255, 240))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(doc, 9, 9)
    p.setBrush(QColor("#6D5BF7"))
    for i, w in enumerate((50, 58, 42)):
        p.drawRoundedRect(QRectF(60, 112 + i * 15, w, 6), 3, 3)
    p.drawRoundedRect(QRectF(60, 164, 60, 24), 6, 6)
    p.setPen(QPen(QColor("#FFFFFF")))
    f = QFont("Segoe UI", 10, QFont.Weight.Bold)
    p.setFont(f)
    p.drawText(QRectF(60, 164, 60, 24), Qt.AlignmentFlag.AlignCenter, "PDF")

    # Title
    p.setPen(QPen(QColor("#FFFFFF")))
    p.setFont(QFont("Segoe UI", 25, QFont.Weight.Bold))
    p.drawText(QRectF(160, 96, W - 190, 42),
               Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, app_name)

    p.setPen(QPen(QColor(255, 255, 255, 205)))
    p.setFont(QFont("Segoe UI", 11))
    p.drawText(QRectF(160, 136, W - 190, 24),
               Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
               f"Version {version}")

    # Divider
    p.setPen(QPen(QColor(255, 255, 255, 70), 1))
    p.drawLine(160, 170, W - 44, 170)

    # Author credit: the name reads large, the role small beneath it.
    p.setPen(QPen(QColor("#FFFFFF")))
    p.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
    p.drawText(QRectF(160, 178, W - 190, 30),
               Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
               DESIGNER_NAME)

    p.setPen(QPen(QColor(255, 255, 255, 190)))
    p.setFont(QFont("Segoe UI", 9))
    p.drawText(QRectF(160, 205, W - 190, 20),
               Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
               DESIGNER_ROLE)

    # Status line
    if message:
        p.setPen(QPen(QColor(255, 255, 255, 175)))
        p.setFont(QFont("Segoe UI", 9))
        p.drawText(QRectF(48, H - 42, W - 96, 20),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, message)

    p.end()
    return pm


class StartupSplash(QWidget):
    """Branded startup screen crediting the author.

    Deliberately a plain widget rather than a QSplashScreen. On Windows,
    QSplashScreen.show() takes about a second to put anything on screen, which
    was the bulk of the program's startup time: the screen meant to make
    launching feel quick was what made it slow. The identical pixmap in an
    ordinary frameless window appears in roughly twenty milliseconds.
    """

    def __init__(self, version=APP_VERSION, parent=None):
        super().__init__(parent)
        self._version = version
        self._pixmap = _render(version=version)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool                  # stays out of the taskbar
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(W, H)
        self._centre_on_screen()

    def _centre_on_screen(self):
        screen = QApplication.primaryScreen()
        if not screen:
            return
        centre = screen.availableGeometry().center()
        self.move(centre.x() - W // 2, centre.y() - H // 2)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._pixmap)
        painter.end()

    def status(self, message: str):
        """Update the progress line without flicker."""
        self._pixmap = _render(version=self._version, message=message)
        self.repaint()
        QApplication.processEvents()

    def finish_after(self, window, min_ms=900):
        """Keep the splash up for at least `min_ms` so it is actually readable."""
        QTimer.singleShot(min_ms, lambda: self.finish(window))

    def finish(self, window):
        """Take the splash down and hand focus to the window behind it."""
        self.close()
        self.deleteLater()
        try:
            window.activateWindow()
            window.raise_()
        except Exception:
            pass
