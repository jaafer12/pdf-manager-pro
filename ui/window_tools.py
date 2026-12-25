# -*- coding: utf-8 -*-
"""
The dialogs the window opens: merge, split, convert, rearrange, print,
password, watermark, compress, extract text, and the about screens.

Lifted out of main_window.py unchanged. Each is a launcher rather than a
feature, so they belong together and away from the window's own machinery.

Design & development: Jaafer Sabah
"""

import os
import sys
from typing import Optional, List

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QToolBar, QStatusBar, QMenuBar, QMenu, QFileDialog,
    QMessageBox, QProgressBar, QLabel, QApplication, QInputDialog, QLineEdit,
    QTabWidget, QTabBar, QPushButton, QSpinBox, QComboBox, QButtonGroup
)
from PyQt6.QtCore import QTimer
import time
import fitz
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize, QUrl, QMimeData
from PyQt6.QtGui import QAction, QIcon, QKeySequence, QDragEnterEvent, QDropEvent

from ui.thumbnail_view import ThumbnailView
from ui.page_preview import PagePreview
from ui.tab_container import DocumentTab
from ui.styles import (
    get_main_stylesheet, get_drop_zone_stylesheet,
    get_drop_zone_active_stylesheet
)
from core.pdf_operations import PDFDocument, merge_pdfs, compress_pdf
# These three were left behind when the main window was split into
# mixins: Help > About and Tools > Compress both stopped with NameError.
from utils import format_file_size, get_pdf_filter
from version import APP_VERSION
from core.text_extractor import extract_text_from_pages


class _CompressWorker(QThread):
    """compress_pdf off the window's thread; done(original, new, error)."""

    done = pyqtSignal(int, int, str)

    def __init__(self, source, target, level):
        super().__init__()
        self.source, self.target, self.level = source, target, level

    def run(self):
        try:
            original, compressed = compress_pdf(self.source, self.target,
                                                self.level)
            self.done.emit(original, compressed, "")
        except Exception as e:
            self.done.emit(0, 0, str(e))


class ToolsMixin:
    """Part of MainWindow. Never instantiated on its own."""

    def show_about(self):
        from ui.about_dialog import AboutDialog
        AboutDialog(APP_VERSION, self).exec()

    def show_whats_new(self):
        from ui.whats_new_dialog import WhatsNewDialog
        WhatsNewDialog(self).exec()

    def show_error_log(self):
        """Open the error log in whatever Windows uses for text files.

        When something goes wrong the log is the only record of where, and it
        used to be reachable only by knowing the folder it lives in. It now
        opens from the Help menu, so it can be read or sent on as it is.
        """
        from core import crash_guard
        from PyQt6.QtGui import QDesktopServices
        path = crash_guard.log_path()
        if not os.path.exists(path) or os.path.getsize(path) == 0:
            QMessageBox.information(
                self, "Error Log",
                "Nothing has gone wrong so far -- the log is empty.\n\n%s"
                % path)
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            QMessageBox.information(
                self, "Error Log",
                "The log could not be opened automatically. It is here:\n\n%s"
                % path)

    def show_shortcuts(self):
        """List every shortcut, grouped, so they are actually discoverable."""
        groups = [
            ("File", [
                ("Ctrl + O", "Open"),
                ("Ctrl + S", "Save"),
                ("Ctrl + Shift + S", "Save As"),
                ("Ctrl + W", "Close file"),
                ("Ctrl + P", "Print"),
            ]),
            ("Edit", [
                ("Ctrl + Z", "Undo"),
                ("Ctrl + Y", "Redo"),
                ("Ctrl + F", "Find in document"),
                ("F3", "Find next"),
                ("Delete", "Delete selected pages"),
            ]),
            ("View", [
                ("Ctrl + +", "Zoom in"),
                ("Ctrl + -", "Zoom out"),
                ("Ctrl + 0", "Fit to width"),
                ("Ctrl + 9", "Fit whole page"),
                ("Ctrl + G", "Go to page"),
                ("Page Up / Page Down", "Previous / next page"),
                ("Ctrl + B", "Show or hide the sidebar"),
                ("Ctrl + T", "Switch light / dark theme"),
            ]),
            ("Tools", [
                ("Ctrl + M", "Merge"),
                ("Ctrl + E", "Split"),
                ("Ctrl + K", "Convert"),
                ("Ctrl + R", "Rearrange pages"),
                ("Ctrl + J", "Compress"),
                ("Ctrl + L", "Protect"),
                ("Ctrl + U", "Watermark"),
                ("Ctrl + H", "Page numbers"),
            ]),
        ]

        rows = []
        for title, entries in groups:
            rows.append(
                f"<tr><td colspan='2' style='padding-top:10px;'>"
                f"<b>{title}</b></td></tr>")
            for keys, what in entries:
                rows.append(
                    f"<tr><td style='padding-right:22px;'><b>{keys}</b></td>"
                    f"<td>{what}</td></tr>")

        box = QMessageBox(self)
        box.setWindowTitle("Keyboard Shortcuts")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText("These work on any keyboard layout, including layouts that "
                    "do not produce Latin letters.")
        box.setInformativeText(
            "<table cellspacing='0' cellpadding='3'>" + "".join(rows) + "</table>")
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.exec()

    def show_merge_dialog(self):
        """Displays the Merge Files window."""
        try:
            from ui.merge_dialog import MergeDialog
            # Seed with the open document so merging onto it takes one less step.
            seed = [self.current_file] if (self.pdf_doc and self.current_file) else None
            # Merge reads the saved file: a page deleted and not yet saved
            # was merged all the same.
            if seed and not self._file_matches_screen("Merge"):
                return
            dialog = MergeDialog(self, initial_files=seed)
            try:
                if dialog.exec():
                    self.statusbar.showMessage("Merged", 3000)
            finally:
                dialog.deleteLater()     # or every visit stays behind
        except ImportError:
            QMessageBox.information(self, "Merge", "Merge could not be started.")

    def _file_matches_screen(self, tool: str) -> bool:
        """Make sure the file on disk is the document on screen.

        Split, Compress, Protect and Watermark read the file from disk. With
        changes not yet saved they silently worked on the old version: delete a
        page and turn another, protect the document, and the protected file
        still had the deleted page in it and the other page upright -- five
        pages out where four were on screen.

        Handing them a temporary copy instead was considered and rejected:
        Compress and Protect refuse to write over the file they read, and a
        copy would slip past that check and let them overwrite the original
        while it is open. So the changes are saved first, with the user's say.
        """
        if not self.pdf_doc or not self.pdf_doc.is_modified:
            return True
        reply = QMessageBox.question(
            self, tool,
            "This document has changes that have not been saved.\n\n"
            "%s works from the saved file, so without saving it would leave "
            "them out. Save the changes and continue?" % tool,
            QMessageBox.StandardButton.Save |
            QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save)
        if reply != QMessageBox.StandardButton.Save:
            return False
        self.save_file()
        # A save that failed -- the file held open elsewhere -- has already
        # said why; the tool must not go on to use the stale file after it.
        return not self.pdf_doc.is_modified

    def show_split_dialog(self):
        """Display the File Split window."""
        if not self.pdf_doc:
            return
        if not self._file_matches_screen("Split"):
            return
        try:
            from ui.split_dialog import SplitDialog
            dialog = SplitDialog(
                self.current_file,
                self.pdf_doc.page_count,
                self
            )
            if dialog.exec():
                self.statusbar.showMessage("Split successfully", 3000)
        except ImportError:
            QMessageBox.information(self, "Split", "Split could not be started.")

    def show_convert_dialog(self):
        """“Display the Convert window."""
        try:
            from ui.convert_dialog import ConvertDialog
            # If a PDF is already open, start on the PDF-to-images side with
            # that document loaded, so the common case takes zero clicks.
            if self.pdf_doc and self.current_file:
                # It converts the saved file: with pages deleted and not yet
                # saved, they came out as pictures all the same.
                if not self._file_matches_screen("Convert"):
                    return
                dialog = ConvertDialog(self, initial_files=[self.current_file],
                                       mode="pdf2img")
            else:
                dialog = ConvertDialog(self)
            if dialog.exec():
                self.statusbar.showMessage("Converted", 3000)
        except ImportError:
            QMessageBox.information(self, "Convert", "Convert could not be started.")

    def show_rearrange_dialog(self):
        """Display the Rearrange Pages window."""
        if not self.pdf_doc:
            return
        from ui.rearrange_dialog import RearrangeDialog

        pages_before = self.pdf_doc.page_count
        dialog = RearrangeDialog(self.pdf_doc, self)
        try:
            self._rearrange_with(dialog, pages_before)
        finally:
            # Let go of the window and the page pictures it holds. Every
            # visit used to leave one behind, attached to this window.
            dialog.deleteLater()

    def _rearrange_with(self, dialog, pages_before):
        """Run the Rearrange window and journal what was done in it."""
        from core.history import (ReorderPages, RotatePages,
                                  DeletePages, InsertPages)
        if not dialog.exec():
            # Cancelled: drop anything the dialog appended to the document.
            dialog.discard_added_pages()
            self._reload_thumbnails()
            return

        new_order = dialog.get_new_order()
        rotations = dialog.get_rotations()
        if not new_order:
            self.statusbar.showMessage("Nothing to apply", 3000)
            return

        original_order = list(range(pages_before))
        changed = False

        # Step 1: deletions first, then whatever shuffle is left.
        #
        # These used to go in together as one reorder, and a reorder records
        # an order and nothing else. Undoing a Rearrange that had deleted a
        # page raised "IndexError: list assignment index out of range", and
        # when the page deleted was the last one it quietly did nothing and
        # the page was gone for good. A deletion has to be journalled as a
        # deletion: that is the operation that keeps the bytes.
        # Counted before anything is removed: the dialog may have appended
        # pages of its own, so this is not pages_before.
        count_now = self.pdf_doc.page_count
        kept = set(new_order)
        removed = [i for i in range(count_now) if i not in kept]

        # Gathered rather than applied one at a time: everything done in one
        # visit to the window goes on the journal as a single undo step.
        edits = []

        # Pages added or copied in the window are on the end of the document
        # already, put there so it could show them, and were never on the
        # journal: Undo left pages added from a file where they were, and
        # after a Copy Page it moved the copy to the end instead of removing
        # it. They are taken off again here and go back on as the first step
        # of the edit, so Undo takes them away with the rest of it.
        added = count_now - pages_before
        if added > 0:
            with self.pdf_doc.editing():
                keeper = fitz.open()
                try:
                    keeper.insert_pdf(self.pdf_doc.doc, from_page=pages_before,
                                      to_page=count_now - 1)
                    payload = keeper.tobytes()
                finally:
                    keeper.close()
                for index in range(count_now - 1, pages_before - 1, -1):
                    self.pdf_doc.doc.delete_page(index)
            edits.append(InsertPages(payload, pages_before, added))

        if removed:
            edits.append(DeletePages(removed))
            changed = True

        # What is left, renumbered to where the pages sit now that the
        # deleted ones have gone.
        moved_up = {}
        position = 0
        for i in range(count_now):
            if i in kept:
                moved_up[i] = position
                position += 1
        shuffle = [moved_up[i] for i in new_order if i in moved_up]

        if shuffle != list(range(len(shuffle))):
            edits.append(ReorderPages(shuffle, len(shuffle)))
            changed = True

        # Pages added in the dialog are already in the document -- it puts
        # them there as they are chosen so it can show them -- so when nothing
        # was moved or deleted as well, the order it hands back is simply
        # 0, 1, 2 ... and the test above sees no change at all. Adding four
        # pages to a three-page file left the thumbnails showing three, the
        # counter saying "Page 1 / 3", and the document unmarked, so closing
        # it threw the new pages away without a word.
        if dialog.pages_added:
            self.pdf_doc.mark_modified()
            changed = True

        # Step 2: rotations, using the indices the pages now occupy.
        if rotations:
            by_angle = {}
            for new_idx, old_idx in enumerate(new_order):
                angle = rotations.get(old_idx)
                if angle:
                    by_angle.setdefault(angle, []).append(new_idx)
            for angle, indices in by_angle.items():
                edits.append(RotatePages(indices, angle))
            changed = True

        if edits:
            self.pdf_doc.push_combined(edits, "the rearranged pages")

        if changed:
            deleted = len(original_order) - len(new_order)
            if deleted > 0:
                msg = f"{deleted} page(s) deleted successfully"
            elif dialog.pages_added:
                added = len(new_order) - len(original_order)
                msg = (f"{added} page(s) added" if added > 0
                       else "Pages updated successfully")
            else:
                msg = "Pages updated successfully"
            # Say it once the thumbnails have finished, or their own message
            # lands on top of it.
            self._message_after_reload = msg
            self.statusbar.showMessage(msg, 3000)
            self._reload_thumbnails()
        self._update_ui_state()

    def show_print_dialog(self):
        """“Display the Print window."""
        if not self.pdf_doc:
            return
        try:
            from ui.print_dialog import PrintDialog
            # The page on screen, for "Current page". It was never passed,
            # so Current page always printed page 1.
            view = self.thumbnail_view
            current = view.currentRow() if view is not None else 0
            dialog = PrintDialog(self.pdf_doc, current_page=max(0, current),
                                 parent=self)
            dialog.exec()
        except ImportError:
            QMessageBox.information(self, "Print", "The print window could not be opened.")

    def show_password_dialog(self):
        """“Display the Protect with Password window."""
        if not self.pdf_doc:
            return
        if not self._file_matches_screen("Protect"):
            return
        try:
            from ui.password_dialog import PasswordDialog
            dialog = PasswordDialog(self.current_file, self)
            if dialog.exec():
                self.statusbar.showMessage("Password protection updated", 3000)
        except ImportError:
            QMessageBox.information(self, "Protect", "Protect could not be started.")

    def show_watermark_dialog(self):
        """“View the water float window."""
        if not self.pdf_doc:
            return
        if not self._file_matches_screen("Watermark"):
            return
        try:
            from ui.watermark_dialog import WatermarkDialog
            dialog = WatermarkDialog(
                self.current_file,
                self.pdf_doc.page_count,
                self
            )
            if dialog.exec():
                self.statusbar.showMessage("Watermark added", 3000)
        except ImportError:
            QMessageBox.information(self, "Watermark", "Watermark could not be started.")

    # ------------------------------------------------------------ updates
    def look_for_update(self):
        """Ask quietly, once the program is up; a new version lights the
        button in the sidebar. With no internet nothing is said."""
        from core import updates
        from ui.update_dialog import Job

        def ask(_job):
            updates.clear()
            return updates.latest()

        def answer(release):
            if updates.is_newer(release.version):
                self._new_release = release
                self.sidebar.offer_update(release.version)
        self._update_job = Job(ask, self)
        self._update_job.done.connect(answer)

    def show_update_dialog(self):
        from ui.update_dialog import UpdateDialog
        dialog = UpdateDialog(self, getattr(self, "_new_release", None))
        dialog.exec()
        dialog.deleteLater()
        if dialog.installing:
            self.close()

    def ready_to_close(self):
        """Nothing left unsaved, or the person is told what is."""
        unsaved = [tab for tab in map(self.tab_widget.widget,
                                      range(self.tab_widget.count()))
                   if getattr(tab, "pdf_doc", None) and tab.pdf_doc.is_modified]
        if not unsaved:
            return True
        QMessageBox.warning(
            self, "Update",
            "Save your changes first, then update:\n\n"
            + "\n".join(os.path.basename(tab.current_file or "Untitled")
                        for tab in unsaved))
        return False

    def show_page_numbers_dialog(self):
        """Display the Page Numbers window, and open what it made."""
        if not self.pdf_doc:
            return
        if not self._file_matches_screen("Page Numbers"):
            return
        from ui.page_numbers_dialog import PageNumbersDialog
        dialog = PageNumbersDialog(self.current_file, self.pdf_doc.page_count,
                                   self)
        try:
            if dialog.exec() and dialog.saved_to:
                if dialog.chk_open_after.isChecked():
                    self.open_file(dialog.saved_to)
                else:
                    self.statusbar.showMessage("Page numbers added", 3000)
        finally:
            dialog.deleteLater()

    def compress_file(self):
        """“Compress File PDF."""
        if not self.pdf_doc:
            return
        if not self._file_matches_screen("Compress"):
            return
        from ui.compress_dialog import ask_level
        level = ask_level(self, self.current_file, self.pdf_doc.page_count)
        if level is None:
            return

        # Beside the file, under its own name: the dialog used to start
        # wherever the last one of any kind had been, with no name at all.
        from utils import get_unique_filepath
        stem = os.path.splitext(self.current_file)[0]
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Save the compressed copy",
            get_unique_filepath(stem + " (compressed).pdf"), get_pdf_filter()
        )
        if not filepath:
            return
        if not filepath.lower().endswith(".pdf"):
            filepath += ".pdf"

        # On a thread of its own: redrawing the pictures of a large scan
        # takes seconds, and the window used to stop answering meanwhile.
        from PyQt6.QtWidgets import QProgressDialog
        busy = QProgressDialog("Compressing %s..." % os.path.basename(
            self.current_file), None, 0, 0, self)
        busy.setWindowTitle("Compress")
        busy.setWindowModality(Qt.WindowModality.WindowModal)
        busy.setMinimumDuration(300)
        worker = _CompressWorker(self.current_file, filepath, level)
        self._compress_worker = worker

        def finished(original, compressed, error):
            busy.reset()
            busy.deleteLater()
            worker.deleteLater()
            self._compress_worker = None
            if error:
                QMessageBox.warning(self, "Compress",
                                    "The file could not be compressed.\n\n%s"
                                    % error)
                return
            saved = (1 - compressed / original) * 100 if original > 0 else 0
            if saved >= 1:
                result = "%.0f%% smaller." % saved
            else:
                result = ("It is no smaller: there was nothing more to "
                          "squeeze out at this level.")
            QMessageBox.information(
                self, "Compress",
                "%s\n\nBefore:  %s\nAfter:   %s\n\nSaved as %s"
                % (result, format_file_size(original),
                   format_file_size(compressed), os.path.basename(filepath)))
            self.statusbar.showMessage("Compressed", 3000)

        worker.done.connect(finished)
        worker.start()

    def extract_text(self):
        """“Extract Text from all File."""
        if not self.pdf_doc:
            return
        try:
            # From the document on screen. It read the saved file, so the
            # text of a page deleted a moment ago was still copied, and a
            # page added was left out.
            text = self.pdf_doc.all_text()
            if text.strip():
                QApplication.clipboard().setText(text)
                reply = QMessageBox.question(
                    self, "Extract Text",
                    f"The text has been copied to the clipboard.\n"
                    f"Do you want to save it as a text file as well?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                )
                if reply == QMessageBox.StandardButton.Yes:
                    save_path, _ = QFileDialog.getSaveFileName(
                        self, "Save text",
                        os.path.splitext(self.current_file)[0] + ".txt",
        """Text Files (*.txt);;All Files (*.*)"""
                    )
                    if save_path:
                        with open(save_path, "w", encoding="utf-8") as f:
                            f.write(text)
                        self.statusbar.showMessage("The text has been saved", 3000)
            else:
                QMessageBox.information(
                    self, "Extract Text",
        """No text found in this file."""
                )
        except Exception as e:
            QMessageBox.warning(self, "Error", f"The text could not be read.\n\n{e}")
