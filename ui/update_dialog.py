# -*- coding: utf-8 -*-
"""
The Update window: is there a new version, what is in it, and one button
that downloads and installs it.

Design & development: Jaafer Sabah
"""
import threading

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (QDialog, QLabel, QPlainTextEdit, QProgressBar,
                             QPushButton)

from core import crash_guard, updates
from ui.styles import get_tool_dialog_stylesheet
from ui.tool_parts import area, enter_presses, main_buttons, shell
from version import APP_VERSION


class Job(QObject):
    """Work done behind the window, looked in on by a timer.

    Not a QThread: one still waiting for the internet when the program closes
    would hold it open, or take it down.
    """

    progress = pyqtSignal(int, int)
    done = pyqtSignal(object)
    failed = pyqtSignal(object)

    def __init__(self, work, parent=None):
        super().__init__(parent)
        self.cancelled = False
        self._seen = self._now = None
        self._end = None
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._look)
        self._timer.start()
        threading.Thread(target=self._run, args=(work,), daemon=True).start()

    def report(self, got, total):
        self._now = (got, total)

    def _run(self, work):
        try:
            self._end = (True, work(self))
        except Exception as e:
            self._end = (False, e)

    def cancel(self):
        self.cancelled = True
        self._timer.stop()

    def _look(self):
        end = self._end
        if self._now != self._seen:
            self._seen = self._now
            self.progress.emit(*self._now)
        if end is not None:
            self._timer.stop()
            (self.done if end[0] else self.failed).emit(end[1])


class UpdateDialog(QDialog):
    def __init__(self, parent=None, release=None):
        super().__init__(parent)
        self.release = None
        self.installing = False         # the installer is running
        self._job = None
        self.setWindowTitle("Update")
        self.setStyleSheet(get_tool_dialog_stylesheet())
        self.setMinimumSize(500, 380)

        root = shell(self)
        panel, col = area("ToolForm", (26, 22, 26, 20), 10, across=False)
        self.title = QLabel()
        self.title.setObjectName("FileName")
        col.addWidget(self.title)
        self.words = QLabel()
        self.words.setObjectName("FileMeta")
        self.words.setWordWrap(True)
        col.addWidget(self.words)
        self.notes = QPlainTextEdit()
        self.notes.setReadOnly(True)
        col.addWidget(self.notes, 1)
        self.bar = QProgressBar()
        col.addWidget(self.bar)
        col.addStretch()
        root.addWidget(panel, 1)

        foot, row = area("ToolFoot")
        row.addStretch()
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.reject)
        self.btn_go = QPushButton("Update Now")
        self.btn_go.clicked.connect(self._go)
        main_buttons(row, self.btn_close, self.btn_go)
        root.addWidget(foot)
        enter_presses(self.btn_go)

        if release is not None:
            self._offer(release)
        else:
            self.check()

    # ------------------------------------------------------------------
    def _show(self, title, words, go=None, notes="", bar=False):
        self.title.setText(title)
        self.words.setText(words)
        self.notes.setPlainText(notes)
        self.notes.setVisible(bool(notes))
        self.bar.setVisible(bar)
        self.btn_go.setVisible(go is not None)
        if go:
            self.btn_go.setText(go)

    def _start(self, work, done, failed):
        if self._job is not None:
            self._job.cancel()      # or its late answer covers the new one
        self._job = Job(work, self)
        self._job.done.connect(done)
        self._job.failed.connect(failed)

    def check(self):
        self._show("Looking for a new version...",
                   "You have version %s." % APP_VERSION, bar=True)
        self.bar.setRange(0, 0)
        self._start(lambda job: updates.latest(), self._offer, self._failed)

    def _offer(self, release):
        if not updates.is_newer(release.version):
            self._show("You have the newest version",
                       "Version %s. There is nothing to update." % APP_VERSION)
            return
        self.release = release
        self._show("Version %s is ready" % release.version,
                   "You have version %s. The download is %d MB; the program "
                   "closes, updates and opens again by itself."
                   % (APP_VERSION, round(release.size / 1e6)),
                   "Update Now", release.notes)

    def _failed(self, error):
        if not isinstance(error, updates.UpdateError):
            crash_guard.note("updating the program", error)
        self._show("The update did not work", str(error), "Try Again")

    def _go(self):
        if self.release is None:
            self.check()
            return
        release = self.release
        self._show("Downloading version %s..." % release.version,
                   "You can close this window to stop.", bar=True)
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self._start(lambda job: updates.download(release, job.report,
                                                 lambda: job.cancelled),
                    self._downloaded, self._failed)
        self._job.progress.connect(
            lambda got, total: self.bar.setValue(got * 100 // max(1, total)))

    def _downloaded(self, path):
        # The program is about to close, so nothing may be left unsaved.
        settled = getattr(self.parent(), "ready_to_close", None)
        if settled is not None and not settled():
            self._offer(self.release)
            return
        try:
            self.installing = updates.install(path)
        except updates.UpdateError as e:
            self._failed(e)
            return
        if self.installing:
            self.accept()
        else:
            self._offer(self.release)

    def done(self, result):
        if self._job is not None:
            self._job.cancel()
        super().done(result)
