import contextlib
import errno
import functools
import os
import shutil
import tempfile
import threading
import fitz
from typing import List, Tuple, Optional, Callable
from PyQt6.QtGui import QImage, QPixmap

from core.history import History, ReorderPages, RotatePages, DeletePages
from core import locked

def _remove_quietly(path) -> None:
    """Delete a temporary file, and never fail the caller because of it."""
    if not path:
        return
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _temporary_beside(path) -> str:
    """An empty file to write the new version into, on the same drive as path.

    It used to go in the Windows temporary folder on C:, and Windows will not
    move a file from one drive to another: every file on D: or a USB stick
    failed to save with "[WinError 17] The system cannot move the file to a
    different disk drive", every time Save was pressed. Written in the file's
    own folder, it can be put in place. A folder that cannot be written to
    falls back to the temporary folder.
    """
    folder = os.path.dirname(os.path.abspath(path))
    stem = os.path.splitext(os.path.basename(path))[0]
    try:
        fd, temp_path = tempfile.mkstemp(suffix=".pdf", dir=folder,
                                         prefix="~%s (saving) " % stem)
    except OSError:
        fd, temp_path = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)
    return temp_path


def _put_in_place(temp_path, path) -> None:
    """Move the new version over the original.

    A move between drives is refused, so when the new version could only be
    written in the temporary folder it is copied over instead and then
    removed. The copy is not done in one step as the move is, which is why it
    is only the fallback; the original was already kept in Backups.
    """
    try:
        os.replace(temp_path, path)
        return
    except OSError as e:
        if getattr(e, "winerror", None) != 17 and e.errno != errno.EXDEV:
            raise
    shutil.copyfile(temp_path, path)
    _remove_quietly(temp_path)


class PDFDocument:
    """
    """
    def __init__(self, filepath: str, password: str = None):
        self._filepath = filepath
        self._is_modified = False
        # Held by whoever is touching the fitz document. The thumbnails are
        # rendered on a thread of their own, straight out of this same object,
        # and deleting a page on the main thread while that thread was part
        # way through rasterising one killed the program outright -- no Python
        # error, no entry in the log, just gone. Re-entrant because the
        # operations call one another.
        self._lock = threading.RLock()
        # Where the work is being kept when the original could not be written
        # over. Nothing while saving is going normally.
        self._rescue_path = None
        self.password = password
        # Edits are journalled as reversible operations rather than as full
        # copies of the file, so undo is cheap and redo becomes possible.
        self.history = History()
        
        try:
            self.doc = fitz.open(filepath)
            if self.doc.needs_pass:
                if password and self.doc.authenticate(password):
                    pass
                else:
                    raise ValueError("This file needs a password, or the password given is wrong.")
        except Exception as e:
            if hasattr(self, 'doc') and self.doc:
                self.doc.close()
            raise RuntimeError(f"The PDF could not be opened: {str(e)}")
        # How the file is locked, read now: writing the document out to
        # memory forgets it. Saving keeps the lock (see core.locked).
        self._encryption = locked.lock_of(self.doc)
        locked.remember(filepath, password)

    @property
    def lock(self):
        """For the thumbnail thread, which reads the document directly."""
        return self._lock

    @contextlib.contextmanager
    def editing(self):
        """For a window that changes the document without going through here.

        The Rearrange window inserts and removes pages itself, so that it can
        show them as they are chosen.
        """
        with self._lock:
            yield self

    @property
    def page_count(self) -> int:
        """Returns the number of pages in the document."""
        return self.doc.page_count

    @property
    def filepath(self) -> str:
        """Returns the current file path."""
        return self._filepath

    @property
    def is_modified(self) -> bool:
        """Determines whether the document has been modified."""
        return self._is_modified

    def get_page_pixmap(self, page_num: int, zoom: float = 1.0) -> 'QPixmap':
        """Extracting page images with a certain accuracy."""
        try:
            page = self.doc[page_num]
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat)
            if pix.n == 1:
                fmt = QImage.Format.Format_Grayscale8
            elif pix.n == 3:
                fmt = QImage.Format.Format_RGB888
            else:
                fmt = QImage.Format.Format_RGBA8888
            
            img = QImage(bytes(pix.samples), pix.width, pix.height, pix.stride, fmt)
            return QPixmap.fromImage(img)
        except Exception as e:
            raise RuntimeError(f"The page could not be drawn: {str(e)}")

    def get_page_thumbnail(self, page_num: int, max_size: int = 200) -> 'QPixmap':
        """Page mini-extraction that preserves aspect ratio."""
        try:
            page = self.doc[page_num]
            rect = page.rect
            if rect.width <= 0 or rect.height <= 0:
                zoom = 1.0
            else:
                zoom = min(max_size / rect.width, max_size / rect.height)
            return self.get_page_pixmap(page_num, zoom)
        except Exception as e:
            raise RuntimeError(f"Failed to extract thumbnail: {str(e)}")

    def get_page_size(self, page_num: int) -> Tuple[float, float]:
        """Get the page dimensions (width, height) in points."""
        try:
            rect = self.doc[page_num].rect
            return rect.width, rect.height
        except Exception as e:
            raise RuntimeError(f"Failed to read page dimensions: {str(e)}")

    def get_page_text(self, page_num: int) -> str:
        """Extract Text from a selected page."""
        try:
            return self.doc[page_num].get_text()
        except Exception as e:
            raise RuntimeError(f"The text could not be read: {str(e)}")

    def delete_pages(self, page_numbers: List[int]) -> None:
        """Delete Selected Pages from the document."""
        unique_pages = sorted(set(page_numbers))
        if not unique_pages:
            return
        if len(unique_pages) >= self.doc.page_count:
            raise RuntimeError("A document needs at least one page, so every page cannot be deleted.")
        try:
            self.history.push(DeletePages(unique_pages), self.doc)
            self._is_modified = True
        except Exception as e:
            raise RuntimeError(f"Failed to delete pages: {str(e)}")

    def rotate_pages(self, page_numbers: List[int], angle: int) -> None:
        """Rotates the selected pages by a certain angle (90, 180, 270)."""
        if not page_numbers:
            return
        try:
            self.history.push(RotatePages(page_numbers, angle), self.doc)
            self._is_modified = True
        except Exception as e:
            raise RuntimeError(f"Failed to rotate Pages: {str(e)}")

    def reorder_pages(self, new_order: List[int]) -> None:
        """Reorder document pages based on the new order list."""
        try:
            self.history.push(
                ReorderPages(new_order, self.doc.page_count), self.doc)
            self._is_modified = True
        except Exception as e:
            raise RuntimeError(f"Failed to reorder Pages: {str(e)}")

    def all_text(self) -> str:
        """The text of every page as it stands now, edits and all."""
        texts = []
        for number in range(self.doc.page_count):
            texts.append(f"--- Page {number + 1} ---")
            texts.append(self.doc[number].get_text())
            texts.append("")
        return "\n".join(texts)

    def mark_modified(self) -> None:
        """Say the document has changed when something changed it directly.

        Almost everything goes through the journal, which sets this itself.
        The Rearrange window is the exception: it inserts added pages straight
        into the document as they are chosen, so that it can show thumbnails
        of them. Nothing then told the document it had changed, and a file
        with pages added to it was closed as though it were untouched.
        """
        self._is_modified = True

    def snapshot(self) -> bytes:
        """The document as it stands now, edits and all, as PDF bytes.

        For work done on another thread that must see what is on screen
        rather than what was last saved: the search.

        A locked document is copied page by page instead. Writing it out to
        memory throws away the key it is locked with, and every save after
        that came out with blank pages (see core.locked).
        """
        if not self._encryption:
            return self.doc.tobytes()
        copy = fitz.open()
        try:
            copy.insert_pdf(self.doc)
            return copy.tobytes()
        finally:
            copy.close()

    def push_combined(self, operations, label: str = "the changes") -> None:
        """Apply several operations and journal them as one undo step."""
        from core.history import CombinedEdit
        if not operations:
            return
        combined = CombinedEdit(operations, label)
        self.history.push(combined, self.doc)
        self._is_modified = True

    def push_operation(self, operation) -> None:
        """Run and journal an operation built by a dialog."""
        self.history.push(operation, self.doc)
        self._is_modified = True

    def extract_pages(self, page_numbers: List[int], output_path: str) -> None:
        """Extract the selected pages to a new PDF file."""
        new_doc = None
        try:
            new_doc = fitz.open()
            for p in page_numbers:
                new_doc.insert_pdf(self.doc, from_page=p, to_page=p)
            new_doc.save(output_path)
        except Exception as e:
            raise RuntimeError(f"Failed to extract pages: {str(e)}")
        finally:
            if new_doc:
                new_doc.close()

    def save(self, output_path: str = None) -> None:
        """Save the document. If no path is provided, the original File will be replaced.

        Replacing the original means writing the whole document to a temporary
        file, letting go of the original so Windows will allow it to be moved
        aside, and then putting the temporary file in its place. The document
        has to be closed for that middle step, and that is where this used to
        lose everything: if the move failed -- the file open in another viewer,
        on a share, or read-only -- the document had already been closed and
        the temporary file, the only copy of the work, was deleted with it.
        Nothing could be saved, edited or even read afterwards.

        Now the temporary file is kept and the document is reopened from it, so
        every edit is still there and Save can simply be pressed again once the
        other program has let the file go.
        """
        from utils import same_file
        # "REPORT.PDF" names the same file as "report.pdf" on Windows; taken
        # for a different one, it was written straight over the open file and
        # failed with "cannot remove file ... Permission denied".
        replacing = (output_path is None or
                     same_file(output_path, self._filepath))

        if not replacing:
            try:
                locked.save(self.doc, output_path, self._encryption,
                            self.password, garbage=4, deflate=True)
            except Exception as e:
                raise RuntimeError(f"Failed to save document: {str(e)}")
            locked.forget(self._filepath)
            locked.remember(output_path, self.password)
            self._filepath = output_path
            self._is_modified = False
            if self._rescue_path:
                # The document is open on the kept copy, and Windows will not
                # delete a file that is open. Move onto the one just written.
                self.doc.close()
                self._reopen_from(output_path)
                self._drop_rescue_copy()
            return

        temp_path = _temporary_beside(self._filepath)
        try:
            locked.save(self.doc, temp_path, self._encryption, self.password,
                        garbage=4, deflate=True)
        except Exception as e:
            # Nothing has been closed or moved yet, so the document is exactly
            # as it was and the half-written temporary file is of no use.
            _remove_quietly(temp_path)
            raise RuntimeError(f"Failed to save document: {str(e)}")

        # Past this line the temporary file holds every edit.
        previous_rescue = self._rescue_path
        self.doc.close()
        try:
            _put_in_place(temp_path, self._filepath)
        except Exception as e:
            if not self._reopen_from(temp_path):
                # It cannot even be reopened; put the document back as the file
                # on disk has it rather than leave a closed one behind.
                self._reopen_from(self._filepath)
                _remove_quietly(temp_path)
                raise RuntimeError(f"Failed to save document: {str(e)}")
            self._rescue_path = temp_path
            _remove_quietly(previous_rescue)
            self._is_modified = True
            raise RuntimeError(
                "%s could not be written over.\n%s\n\n"
                "Nothing has been lost: your changes are still open here, and "
                "a copy of them is at\n%s\n\n"
                "Close the file in any other program that has it open, then "
                "press Save again."
                % (os.path.basename(self._filepath), e, temp_path))

        self.doc = fitz.open(self._filepath)
        if self.doc.needs_pass and self.password:
            self.doc.authenticate(self.password)    # it is still locked
        self._is_modified = False
        self._rescue_path = None
        _remove_quietly(previous_rescue)

    def _reopen_from(self, path) -> bool:
        """Put a live document back in place of the one that had to be closed."""
        try:
            self.doc = fitz.open(path)
            if self.doc.needs_pass and self.password:
                self.doc.authenticate(self.password)
            return True
        except Exception:
            return False

    def _drop_rescue_copy(self) -> None:
        """Let go of a kept copy once the work has reached a file for good."""
        _remove_quietly(self._rescue_path)
        self._rescue_path = None

    def save_state(self) -> None:
        """Kept for callers that predate the journal; the journal needs no snapshot."""
        return

    def undo(self) -> bool:
        """Reverse the last edit."""
        try:
            label = self.history.undo(self.doc)
        except Exception as e:
            raise RuntimeError(f"Undo operation failed: {str(e)}")
        if label is None:
            return False
        self._is_modified = True
        return True

    def redo(self) -> bool:
        """Re-apply the edit that was just undone."""
        try:
            label = self.history.redo(self.doc)
        except Exception as e:
            raise RuntimeError(f"Redo operation failed: {str(e)}")
        if label is None:
            return False
        self._is_modified = True
        return True

    @property
    def can_undo(self) -> bool:
        return self.history.can_undo

    @property
    def can_redo(self) -> bool:
        return self.history.can_redo

    def close(self) -> None:
        """Close the document and drop its edit history."""
        try:
            if getattr(self, 'doc', None):
                self.doc.close()
            self.history.clear()
        except Exception as e:
            print(f'Error: {e}')
        # The kept copy is only useful while this document is open; whoever
        # closes it has already been asked about the unsaved changes.
        _remove_quietly(getattr(self, '_rescue_path', None))
        self._rescue_path = None
        locked.forget(getattr(self, '_filepath', None))


def _under_the_lock(method):
    """Run a method with the document held, so no other thread is inside it."""
    @functools.wraps(method)
    def guarded(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return guarded


# Listed here rather than decorated one by one, so that what is guarded can be
# read at a glance and nothing is quietly left out. Everything below either
# reads pages out of the fitz document or changes them; save() is on the list
# because it closes the document and opens it again, which is the worst thing
# of all to do underneath another thread.
for _name in ("get_page_pixmap", "get_page_thumbnail", "get_page_size",
              "get_page_text", "delete_pages", "rotate_pages",
              "reorder_pages", "push_combined", "push_operation",
              "extract_pages", "save", "undo", "redo", "close", "snapshot",
              "all_text"):
    setattr(PDFDocument, _name, _under_the_lock(getattr(PDFDocument, _name)))
del _name


class MergeCancelled(Exception):
    """The merge was stopped before anything was written."""


def merge_pdfs(file_paths: List[str], output_path: str,
               progress_callback: Callable = None, interleave: bool = False,
               page_selections: Optional[List[Optional[List[int]]]] = None,
               should_cancel: Optional[Callable[[], bool]] = None,
               file_bookmarks: bool = False) -> None:
    """Merge PDFs into one file.

    page_selections, when given, runs parallel to file_paths and names the pages
    to take from each one (0-based). None means the whole document.

    should_cancel is asked between files and pages. Cancel in the Merge window
    used to wait for the whole merge and then let it write the file all the
    same; now nothing is written once it says stop.

    The bookmarks of the files come along, pointing at the pages where those
    pages now are; they used to be dropped, so three files with bookmarks
    made a file with none. file_bookmarks adds one bookmark per file as well,
    named after it, with the file's own bookmarks under it.
    """
    def check():
        if should_cancel is not None and should_cancel():
            raise MergeCancelled()

    doc = None
    sources = []
    placed = {}          # (file, page in it) -> page in the result
    try:
        doc = fitz.open()
        total = len(file_paths)
        if page_selections is None:
            page_selections = [None] * total

        for path in file_paths:
            check()
            sources.append(locked.open_pdf(path))

        def pages_of(index):
            source = sources[index]
            chosen = page_selections[index]
            if chosen is None:
                return list(range(source.page_count))
            return [p for p in chosen if 0 <= p < source.page_count]

        if not interleave:
            for index, source in enumerate(sources):
                check()
                wanted = pages_of(index)
                # A run of pages in order goes in with one call; page by
                # page is much slower, and the whole file is one run.
                for first, last in _runs(wanted):
                    check()
                    start = doc.page_count
                    doc.insert_pdf(source, from_page=first, to_page=last)
                    for offset, page in enumerate(range(first, last + 1)):
                        placed.setdefault((index, page), start + offset)
                if progress_callback:
                    progress_callback(index + 1, total)
        else:
            selected = [pages_of(i) for i in range(total)]
            longest = max((len(s) for s in selected), default=0)
            for position in range(longest):
                check()
                for index, source in enumerate(sources):
                    if position < len(selected[index]):
                        page = selected[index][position]
                        placed.setdefault((index, page), doc.page_count)
                        doc.insert_pdf(source, from_page=page, to_page=page)
                if progress_callback:
                    progress_callback(position + 1, longest)

        if doc.page_count == 0:
            raise ValueError("The selection produced no pages.")

        _carry_bookmarks(doc, file_paths, sources, placed, file_bookmarks)
        check()
        doc.save(output_path)
    except MergeCancelled:
        raise
    except Exception as e:
        raise RuntimeError(f"Failed to merge files: {str(e)}")
    finally:
        if doc:
            doc.close()
        for source in sources:
            try:
                source.close()
            except Exception:
                pass


def _runs(pages):
    """[0, 1, 2, 7, 8, 4] -> [(0, 2), (7, 8), (4, 4)], order kept."""
    runs = []
    for page in pages:
        if runs and page == runs[-1][1] + 1:
            runs[-1][1] = page
        else:
            runs.append([page, page])
    return [tuple(run) for run in runs]


def _carry_bookmarks(doc, file_paths, sources, placed, file_bookmarks):
    """Give the merged file the bookmarks of the files it was made from."""
    toc = []
    level_before = 0
    for index, source in enumerate(sources):
        positions = [page for (f, _), page in placed.items() if f == index]
        if not positions:
            continue
        if file_bookmarks:
            name = os.path.splitext(os.path.basename(file_paths[index]))[0]
            toc.append([1, name, min(positions) + 1])
            level_before = 1
        shift = 1 if file_bookmarks else 0
        try:
            entries = source.get_toc(simple=True)
        except Exception:
            entries = []
        for level, title, page in (e[:3] for e in entries):
            target = placed.get((index, page - 1))
            if target is None:
                continue                 # its page was left out
            # A bookmark whose parent was left out moves up to where it fits.
            level = max(1, min(level + shift, level_before + 1))
            toc.append([level, title, target + 1])
            level_before = level
        if file_bookmarks:
            level_before = 1
    if not toc:
        return
    try:
        doc.set_toc(toc)
    except Exception as e:
        # Bookmarks are a help; never lose the merge over them.
        from core import crash_guard
        crash_guard.note("adding bookmarks to the merged file", e)


def split_pdf(file_path: str, output_dir: str, mode: str = 'each', ranges: str = None, progress_callback: Callable = None) -> List[str]:
    """Split PDF File based on the selected mode."""
    doc = None
    try:
        os.makedirs(output_dir, exist_ok=True)
        doc = locked.open_pdf(file_path)
        total_pages = len(doc)
        output_files = []
        base_name = os.path.splitext(os.path.basename(file_path))[0]
        
        if mode == 'each':
            for i in range(total_pages):
                new_doc = fitz.open()
                new_doc.insert_pdf(doc, from_page=i, to_page=i)
                out_path = os.path.join(output_dir, f"{base_name}_page_{i+1}.pdf")
                new_doc.save(out_path)
                new_doc.close()
                output_files.append(out_path)
                if progress_callback:
                    progress_callback(i + 1, total_pages)
        elif mode == 'range' and ranges:
            parts = ranges.split(',')
            for i, part in enumerate(parts):
                part = part.strip()
                if '-' in part:
                    start_str, end_str = part.split('-')
                    start = int(start_str) - 1
                    end = int(end_str) - 1
                else:
                    start = int(part) - 1
                    end = start
                
                start = max(0, min(start, total_pages - 1))
                end = max(0, min(end, total_pages - 1))
                if start > end:
                    start, end = end, start
                
                new_doc = fitz.open()
                new_doc.insert_pdf(doc, from_page=start, to_page=end)
                out_path = os.path.join(output_dir, f"{base_name}_part_{i+1}.pdf")
                new_doc.save(out_path)
                new_doc.close()
                output_files.append(out_path)
                if progress_callback:
                    progress_callback(i + 1, len(parts))
        return output_files
    except Exception as e:
        raise RuntimeError(f"The file could not be split: {str(e)}")
    finally:
        if doc:
            doc.close()


# How hard Compress works. Lossless only tidied the file and squeezed its
# streams, which leaves a scan as it was: a 3.0 MB scanned file came out at
# 3.0 MB. The pictures are where the size is, so the other two levels draw
# the large ones again at a lower resolution: 1.8 MB and 0.4 MB.
COMPRESS_LEVELS = {
    "lossless": {"label": "Lossless — tidy the file, pictures untouched",
                 "dpi": None, "quality": 0},
    "balanced": {"label": "Balanced — pictures at 150 dpi, good for printing",
                 "dpi": 150, "quality": 75},
    "smallest": {"label": "Smallest — pictures at 100 dpi, for e-mail",
                 "dpi": 100, "quality": 60},
}
DEFAULT_COMPRESS_LEVEL = "balanced"


def compress_pdf(input_path: str, output_path: str,
                 level: str = "lossless") -> Tuple[int, int]:
    """Compress PDF file and reduce its size."""
    doc = None
    try:
        original_size = os.path.getsize(input_path)
        from utils import same_file
        if same_file(input_path, output_path):
            raise ValueError("Choose a different name: the compressed copy "
                             "cannot replace the file it is made from.")
        doc = locked.open_pdf(input_path)
        preset = COMPRESS_LEVELS.get(level, COMPRESS_LEVELS["lossless"])
        if preset["dpi"]:
            # Only pictures drawn finer than a little above the target are
            # redrawn, so a page already at 150 dpi is not made worse.
            doc.rewrite_images(dpi_threshold=preset["dpi"] + 30,
                               dpi_target=preset["dpi"],
                               quality=preset["quality"])
        # A locked file comes out locked, with its own password.
        locked.save(doc, output_path, locked.lock_of(doc),
                    locked.password_for(input_path),
                    garbage=4, deflate=True, clean=True)
        new_size = os.path.getsize(output_path)
        return original_size, new_size
    except Exception as e:
        raise RuntimeError(f"Failed to compress document: {str(e)}")
    finally:
        if doc:
            doc.close()


def protect_pdf(input_path: str, output_path: str, user_password: str, owner_password: str = None) -> None:
    """Encrypt and Protect PDF File with Password."""
    doc = None
    try:
        if os.path.abspath(input_path) == os.path.abspath(output_path):
            raise ValueError("Choose a different name: the protected copy cannot replace the file it is made from.")
        doc = locked.open_pdf(input_path)
        perm = fitz.PDF_PERM_PRINT | fitz.PDF_PERM_COPY
        doc.save(
            output_path,
            encryption=fitz.PDF_ENCRYPT_AES_256,
            owner_pw=owner_password or user_password,
            user_pw=user_password,
            permissions=perm
        )
    except Exception as e:
        raise RuntimeError(f"Failed to protect Document: {str(e)}")
    finally:
        if doc:
            doc.close()


def remove_protection(input_path: str, output_path: str, password: str) -> None:
    """Remove Protect File PDF with the given password."""
    doc = None
    try:
        if os.path.abspath(input_path) == os.path.abspath(output_path):
            raise ValueError("No. Protect and Save files with the same name can be removed directly.")
        doc = fitz.open(input_path)
        if doc.needs_pass:
            if not doc.authenticate(password):
                raise ValueError("The password is incorrect.")
        doc.save(output_path, encryption=fitz.PDF_ENCRYPT_NONE)
    except Exception as e:
        raise RuntimeError(f"Failed to remove Protect: {str(e)}")
    finally:
        if doc:
            doc.close()
