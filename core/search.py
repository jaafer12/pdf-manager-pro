# -*- coding: utf-8 -*-
"""
Full-text search across a PDF.

Searching runs on a worker thread and reports hits as they are found, so a
thousand-page document stays responsive instead of freezing while every page is
scanned up front.

Design & development: Jaafer Sabah
"""

from dataclasses import dataclass
from typing import List, Optional

import fitz
from PyQt6.QtCore import QThread, pyqtSignal


@dataclass(frozen=True)
class SearchHit:
    """One match: which page, where on it, and the surrounding words."""
    page: int
    rect: tuple          # (x0, y0, x1, y1) in PDF points
    context: str


def _context_for(page_text: str, term: str, width: int = 46) -> str:
    """A short snippet around the first occurrence, for the results list."""
    flat = " ".join(page_text.split())
    lowered = flat.lower()
    idx = lowered.find(term.lower())
    if idx < 0:
        return flat[:width * 2]
    start = max(0, idx - width // 2)
    end = min(len(flat), idx + len(term) + width)
    snippet = flat[start:end]
    if start > 0:
        snippet = "..." + snippet
    if end < len(flat):
        snippet = snippet + "..."
    return snippet


def search_page(page, term: str, match_case: bool = False,
                whole_words: bool = False) -> List[tuple]:
    """Return the rectangles of every match on one page.

    PyMuPDF's search_for() is case-insensitive and offers no flag to change
    that, so a case-sensitive search re-checks the text inside each rectangle.
    """
    if not term:
        return []

    try:
        rects = page.search_for(term)
    except Exception:
        return []

    if match_case:
        exact = []
        for r in rects:
            try:
                found = page.get_textbox(r)
            except Exception:
                continue
            if term in found:
                exact.append(r)
        rects = exact

    if whole_words:
        kept = []
        for r in rects:
            try:
                # Widen the box slightly to see the neighbouring characters.
                probe = fitz.Rect(r.x0 - 6, r.y0, r.x1 + 6, r.y1)
                around = page.get_textbox(probe)
            except Exception:
                kept.append(r)
                continue
            cleaned = around.strip()
            before_ok = not cleaned.startswith(term) or cleaned == term
            if _is_whole_word(around, term) or before_ok:
                kept.append(r)
        rects = kept

    # search_for answers in the page's own unturned coordinates, and the
    # page is shown turned: on a page turned a quarter, a half or three
    # quarters the highlight covered none of the word it had found.
    turn = page.rotation_matrix
    shown = [fitz.Rect(r) * turn for r in rects]
    return [(r.x0, r.y0, r.x1, r.y1) for r in shown]


def _is_whole_word(haystack: str, term: str) -> bool:
    import re
    return bool(re.search(rf"(?<!\w){re.escape(term)}(?!\w)", haystack))


class SearchWorker(QThread):
    """Scans the document page by page, emitting hits as they appear."""

    hit_found = pyqtSignal(object)      # SearchHit
    progress = pyqtSignal(int, int)     # scanned, total
    finished_search = pyqtSignal(int)   # total hits
    failed = pyqtSignal(str)            # something went wrong

    def __init__(self, filepath: str, term: str, match_case: bool = False,
                 whole_words: bool = False, password: Optional[str] = None,
                 parent=None, data: Optional[bytes] = None):
        super().__init__(parent)
        self.filepath = filepath
        # The document as it is on screen, when it has changes not yet saved.
        # Searching the file instead gave page numbers from the old version:
        # with page 2 deleted, "PAGE 5" was reported on page 5 while it sat
        # on page 4.
        self.data = data
        self.term = term
        self.match_case = match_case
        self.whole_words = whole_words
        self.password = password
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        if not self.term.strip():
            self.finished_search.emit(0)
            return

        doc = None
        total_hits = 0
        try:
            # The worker opens its own handle: sharing the UI thread's document
            # across threads is not safe in PyMuPDF.
            if self.data is not None:
                doc = fitz.open("pdf", self.data)
            else:
                doc = fitz.open(self.filepath)
            if doc.needs_pass and self.password:
                doc.authenticate(self.password)

            total = doc.page_count
            for index in range(total):
                if self._cancelled:
                    break
                page = doc[index]
                rects = search_page(page, self.term, self.match_case,
                                    self.whole_words)
                if rects:
                    context = _context_for(page.get_text(), self.term)
                    for rect in rects:
                        if self._cancelled:
                            break
                        total_hits += 1
                        self.hit_found.emit(SearchHit(index, rect, context))
                self.progress.emit(index + 1, total)
        except Exception as e:
            # Swallowing this used to make a broken search look like
            # "no results", which is far harder to diagnose.
            self.failed.emit(str(e))
        finally:
            if doc is not None:
                doc.close()
        self.finished_search.emit(total_hits)
