# -*- coding: utf-8 -*-
"""
Switching the theme while a closed window is still waiting to be tidied away.

Qt restyles from a list of every widget. When Python's garbage collector ran in
the middle of that, it deleted widgets still on the list and the program died
with an access violation. It runs in a process of its own, because the failure
is a crash.

Design & development: Jaafer Sabah
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PROGRAM = """
import gc, os
from PyQt6.QtWidgets import QApplication, QWidget
app = QApplication([])
from ui import styles
app.setStyleSheet(styles.get_main_stylesheet())
from ui.main_window import MainWindow
from ui.convert_dialog import ConvertDialog

class Called(QWidget):
    # Any widget of ours that Qt calls back while it restyles; the collector
    # may start on any line of Python, if it is allowed to.
    armed = False
    def changeEvent(self, event):
        if Called.armed and gc.isenabled():
            Called.armed = False
            gc.collect()

called = [Called() for _ in range(40)]
window = MainWindow()
window.show()
app.processEvents()
gc.collect()
gc.disable()
for _ in range(3):
    for _ in range(4):
        closed = ConvertDialog(None)
        closed.itself = closed
        closed.show()
        app.processEvents()
        closed.hide()
        del closed
    Called.armed = True
    gc.set_threshold(100000, 1000, 1000)
    gc.enable()
    window.toggle_app_theme()
    assert gc.isenabled()
    gc.disable()
print("survived", flush=True)
os._exit(0)
"""


def test_the_theme_changes_while_closed_windows_wait_to_be_tidied(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=ROOT,
               PDFMANAGER_SANDBOX=str(tmp_path))
    done = subprocess.run([sys.executable, "-c", PROGRAM], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=120)
    assert "survived" in done.stdout, (done.returncode, done.stderr[-1500:])
