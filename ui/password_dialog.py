from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QPushButton,
                             QLineEdit, QFileDialog, QMessageBox,
                             QStackedWidget, QWidget)
from PyQt6.QtCore import Qt, QThread, pyqtSignal

from core.pdf_operations import protect_pdf, remove_protection
import os

from ui.icons import make_icon
from ui.segments import Segment, SegmentRow
from ui.styles import get_tool_dialog_stylesheet
from ui.theme import get_current_theme
from ui.tool_parts import (area, enter_presses, file_card, form_row,
                           main_buttons, shell)
from utils import beside, get_pdf_filter, get_unique_filepath, same_file

class Worker(QThread):
    finished = pyqtSignal(bool, str)
    progress = pyqtSignal(int, int)
    
    def __init__(self, func, *args, **kwargs):
        super().__init__()
        self.func = func
        self.args = args
        self.kwargs = kwargs
    
    def run(self):
        try:
            import inspect
            sig = inspect.signature(self.func)
            if 'progress_callback' in sig.parameters and 'progress_callback' not in self.kwargs:
                self.kwargs['progress_callback'] = self.progress.emit
            self.func(*self.args, **self.kwargs)
            self.finished.emit(True, 'The operation was completed with success')
        except Exception as e:
            self.finished.emit(False, str(e))

class PasswordDialog(QDialog):
    def __init__(self, pdf_path: str, parent=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        
        self.setWindowTitle('Protect PDF')
        self.setMinimumSize(520, 460)
        self.resize(580, 470)
        self.setStyleSheet(get_tool_dialog_stylesheet())
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        
        self.init_ui()
        # Where to save used to be left empty, and a name typed there went
        # into whatever folder the program was started from. Both tabs now
        # start with a place beside the original.
        folder = os.path.dirname(os.path.abspath(pdf_path))
        stem = os.path.splitext(os.path.basename(pdf_path))[0]
        self.t1_out_path.setText(get_unique_filepath(
            os.path.join(folder, stem + " (protected).pdf")))
        self.t2_out_path.setText(get_unique_filepath(
            os.path.join(folder, stem + " (unlocked).pdf")))

    def init_ui(self):
        root = shell(self)
        panel, layout = area("ToolForm", (24, 22, 24, 20), 12, across=False)
        layout.addWidget(file_card(self.pdf_path, self._page_count()))
        layout.addSpacing(4)

        self.btn_add = Segment('Add a password')
        self.btn_take_off = Segment('Remove the password')
        which = SegmentRow(self.btn_add, self.btn_take_off)
        self.btn_add.setChecked(True)
        layout.addWidget(which)
        layout.addSpacing(4)

        self.tabs = QStackedWidget()
        self.tabs.addWidget(self._build_add_page())
        self.tabs.addWidget(self._build_remove_page())
        layout.addWidget(self.tabs, 1)
        root.addWidget(panel, 1)

        foot, bottom_layout = area("ToolFoot")
        self.lbl_match = QLabel("")
        self.lbl_match.setObjectName("PasswordNote")
        bottom_layout.addWidget(self.lbl_match, 1)
        self.btn_cancel = QPushButton('Cancel')
        self.btn_protect = QPushButton('Protect')
        self.btn_remove = QPushButton('Remove')
        main_buttons(bottom_layout, self.btn_cancel, self.btn_protect)
        self.btn_remove.setProperty('cssClass', 'primary')
        self.btn_remove.setMinimumSize(140, 40)
        self.btn_remove.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_remove.setVisible(False)
        bottom_layout.addWidget(self.btn_remove)
        root.addWidget(foot)

        # Connections
        self.btn_take_off.toggled.connect(self._on_which)
        for box in (self.user_pwd, self.confirm_pwd):
            box.textChanged.connect(self._say_match)
        self.t1_btn_browse.clicked.connect(self.browse_t1)
        self.t2_btn_browse.clicked.connect(self.browse_t2)
        self.btn_protect.clicked.connect(self.protect_file)
        self.btn_remove.clicked.connect(self.remove_pwd)
        self.btn_cancel.clicked.connect(self.reject)
        self._on_which(False)

    def _page_count(self):
        """How many pages, or None for a file whose password is not known."""
        from core import locked
        try:
            with locked.open_pdf(self.pdf_path) as doc:
                return doc.page_count
        except Exception:
            return None     # the card is a courtesy; it goes without

    def _password_box(self, hint):
        """A password field with an eye in it to show what was typed."""
        box = QLineEdit()
        box.setEchoMode(QLineEdit.EchoMode.Password)
        box.setPlaceholderText(hint)
        eye = box.addAction(
            make_icon("eye", get_current_theme()["TEXT_SECONDARY"], 16),
            QLineEdit.ActionPosition.TrailingPosition)
        eye.setToolTip("Show or hide the password")
        eye.triggered.connect(lambda: box.setEchoMode(
            QLineEdit.EchoMode.Normal
            if box.echoMode() == QLineEdit.EchoMode.Password
            else QLineEdit.EchoMode.Password))
        return box

    def _output_boxes(self):
        path, browse = QLineEdit(), QPushButton('Browse...')
        path.setPlaceholderText('Save path...')
        browse.setProperty('cssClass', 'secondary')
        return path, browse

    def _page(self):
        page = QWidget()
        rows = QVBoxLayout(page)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(10)
        return page, rows

    def _build_add_page(self):
        page, rows = self._page()
        self.user_pwd = self._password_box('Needed to open the file')
        form_row(rows, 'Password', (self.user_pwd, 1), stretch=False)
        self.confirm_pwd = self._password_box('The same password again')
        form_row(rows, 'Repeat', (self.confirm_pwd, 1), stretch=False)
        self.owner_pwd = self._password_box('Optional: needed to change the file')
        form_row(rows, 'For editing', (self.owner_pwd, 1), stretch=False)
        self.t1_out_path, self.t1_btn_browse = self._output_boxes()
        form_row(rows, 'Save to', (self.t1_out_path, 1), self.t1_btn_browse,
                 stretch=False)
        rows.addStretch()
        return page

    def _build_remove_page(self):
        page, rows = self._page()
        self.current_pwd = self._password_box('The password it has now')
        form_row(rows, 'Password', (self.current_pwd, 1), stretch=False)
        self.t2_out_path, self.t2_btn_browse = self._output_boxes()
        form_row(rows, 'Save to', (self.t2_out_path, 1), self.t2_btn_browse,
                 stretch=False)
        rows.addStretch()
        return page

    def _on_which(self, removing):
        self.tabs.setCurrentIndex(1 if removing else 0)
        self.btn_protect.setVisible(not removing)
        self.btn_remove.setVisible(removing)
        # Enter presses the button that is showing.
        enter_presses(self.btn_remove if removing else self.btn_protect,
                      self.current_pwd if removing else self.user_pwd)
        self._say_match()

    def _say_match(self, *_):
        """Say that the two differ while they are typed, not after."""
        first, again = self.user_pwd.text(), self.confirm_pwd.text()
        differ = (self.tabs.currentIndex() == 0 and bool(again)
                  and first != again)
        self.lbl_match.setText('The two passwords differ' if differ else '')
        self.lbl_match.setStyleSheet(
            'color: %s; font-weight: 600;' % get_current_theme()['DANGER'])

    def browse_t1(self):
        path, _ = QFileDialog.getSaveFileName(
            self, 'Save as', self.t1_out_path.text().strip(), get_pdf_filter())
        if path:
            self.t1_out_path.setText(path)

    def browse_t2(self):
        path, _ = QFileDialog.getSaveFileName(
            self, 'Save as', self.t2_out_path.text().strip(), get_pdf_filter())
        if path:
            self.t2_out_path.setText(path)

    def _output(self, line_edit):
        """The save path, made whole and checked; None to stop."""
        out_path = beside(line_edit.text(), self.pdf_path)
        if not out_path:
            QMessageBox.warning(self, 'Warning', 'Please specify a save path.')
            return None
        if not out_path.lower().endswith('.pdf'):
            out_path += '.pdf'
        if same_file(out_path, self.pdf_path):
            QMessageBox.warning(
                self, 'Warning',
                'Choose a different name. The new copy cannot replace the '
                'original while it is open here.')
            return None
        if os.path.exists(out_path):
            reply = QMessageBox.question(
                self, 'Replace file?',
                '%s already exists. Replace it?' % os.path.basename(out_path),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes:
                return None
        line_edit.setText(out_path)
        self._out_path = out_path
        return out_path
            
    def protect_file(self):
        pwd = self.user_pwd.text()
        conf = self.confirm_pwd.text()
        owner = self.owner_pwd.text()
        if not pwd:
            QMessageBox.warning(self, 'Warning', 'Please enter your password.')
            return
        if pwd != conf:
            QMessageBox.warning(self, 'Warning', 'The passwords do not match.')
            return
        out_path = self._output(self.t1_out_path)
        if out_path is None:
            return

        self.btn_protect.setEnabled(False)
        self.worker = Worker(protect_pdf, self.pdf_path, out_path, pwd, owner)
        self.worker.finished.connect(self.on_finished)
        self.worker.start()
        
    def remove_pwd(self):
        pwd = self.current_pwd.text()
        if not pwd:
            QMessageBox.warning(self, 'Warning', 'Please enter your current password.')
            return
        out_path = self._output(self.t2_out_path)
        if out_path is None:
            return

        self.btn_remove.setEnabled(False)
        self.worker = Worker(remove_protection, self.pdf_path, out_path, pwd)
        self.worker.finished.connect(self.on_finished)
        self.worker.start()
        
    def on_finished(self, success, msg):
        self.btn_protect.setEnabled(True)
        self.btn_remove.setEnabled(True)
        
        if success:
            QMessageBox.information(
                self, 'Success',
                'Saved as %s\nin %s' % (os.path.basename(self._out_path),
                                        os.path.dirname(self._out_path)))
            self.accept()
        else:
            QMessageBox.critical(self, 'Error', f'Error occurred:\n{msg}')

    def _wait_for_threads(self):
        worker = getattr(self, 'worker', None)
        if worker is not None and worker.isRunning():
            worker.wait()

    def reject(self):
        self._wait_for_threads()
        super().reject()

    def closeEvent(self, event):
        self._wait_for_threads()
        super().closeEvent(event)
