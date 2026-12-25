# -*- coding: utf-8 -*-
"""
The thread that draws the thumbnails, and how it was killing the program.

Editing a document cancels the running thumbnail thread and starts another.
Cancelling does not unsend what the thread has already emitted: its "finished"
notice is queued, and it is delivered after the replacement thread is up and
running. The handler ended with

    loader = getattr(tab, "thumbnail_loader", None)
    ...
    loader.deleteLater()

which read whatever was in that attribute at the time -- by then, the new
thread. Destroying a running QThread aborts the process on the spot: exit code
0xC0000409, no Python error, nothing written to the crash log, the window
simply gone. Deleting one page of a 400-page document did it every time.

    mode=plain      loader stopped, deleting ... exit: 0xC0000409
    mode=noreload   loader stopped, deleting ... SURVIVED

The thread that finished is now passed to the handler, so a notice from a
thread that is no longer the tab's own is cleared away and nothing else is
touched.

Design & development: Jaafer Sabah
"""
import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer


@pytest.fixture
def many_pages(tmp_path):
    """Enough pages that the thread is still working when we interrupt it."""
    doc = fitz.open()
    for i in range(400):
        doc.new_page(width=595, height=842).insert_text(
            (60, 120), "PAGE %d" % (i + 1), fontsize=40)
    path = str(tmp_path / "many.pdf")
    doc.save(path)
    doc.close()
    return path


def settle(qapp, ms):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


def open_partly(qapp, window, path, ms=350):
    """Open a document and come back while its thumbnails are still loading.

    Pumped until a few thumbnails exist rather than for a fixed time: the
    thread gets through four hundred of them in about a third of a second, so
    a fixed wait is as likely to catch the end of the run as the middle of it.
    """
    window.open_file(path)
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 8000:
        qapp.processEvents()
        tab = window._current_tab
        loader = getattr(tab, "thumbnail_loader", None) if tab else None
        if loader is None or not loader.isRunning():
            continue
        if tab.thumbnail_view.count() >= 5:
            break
    return window._current_tab


# ============================================ the notice from a dead run
def test_a_stale_notice_does_not_take_the_running_thread(qapp, fresh_window,
                                                         many_pages):
    """The crash, as directly as it can be asked without ending the test run."""
    window = fresh_window
    tab = open_partly(qapp, window, many_pages)
    live = tab.thumbnail_loader
    assert live is not None and live.isRunning()

    class NotTheOne:
        """Stands in for the thread that was cancelled a moment ago."""
        def isRunning(self):
            return False

        def cancel(self):
            pass

        def wait(self, _ms=0):
            return True

        def deleteLater(self):
            pass

    window._on_thumbnails_loaded(tab, NotTheOne())

    assert tab.thumbnail_loader is live, \
        "the running thread was let go of because an older one finished"
    assert live.isRunning() or live.isFinished()


def test_a_stale_notice_adds_no_thumbnails(qapp, fresh_window, many_pages):
    """Measured across the call alone: the live thread is adding its own."""
    from PyQt6.QtGui import QImage
    window = fresh_window
    tab = open_partly(qapp, window, many_pages)

    class NotTheOne:
        pass

    before = tab.thumbnail_view.count()
    window._on_thumbnail_ready(
        tab, 0, QImage(10, 10, QImage.Format.Format_RGB888), NotTheOne())
    assert tab.thumbnail_view.count() == before, \
        "a page from an abandoned run was added to the list"

    # And the tab's own thread is still listened to.
    before = tab.thumbnail_view.count()
    window._on_thumbnail_ready(
        tab, 0, QImage(10, 10, QImage.Format.Format_RGB888),
        tab.thumbnail_loader)
    assert tab.thumbnail_view.count() == before + 1, \
        "a page from the running thread was dropped"


def test_the_real_notice_is_still_acted_on(qapp, fresh_window, many_pages):
    window = fresh_window
    tab = open_partly(qapp, window, many_pages, ms=200)
    loader = tab.thumbnail_loader
    loader.cancel()
    loader.wait(4000)
    window._on_thumbnails_loaded(tab, loader)
    assert tab.thumbnail_loader is None, "the finished thread was not let go of"


# ==================================== editing while it is still loading
def test_deleting_a_page_while_the_thumbnails_load(qapp, fresh_window,
                                                   many_pages):
    """This is the one that used to end the process rather than fail."""
    window = fresh_window
    tab = open_partly(qapp, window, many_pages)
    assert tab.thumbnail_loader.isRunning(), "too quick: nothing to interrupt"

    window.delete_pages([3])
    settle(qapp, 6000)

    assert window.pdf_doc.page_count == 399
    assert tab.thumbnail_view.count() == 399


def test_rotating_while_the_thumbnails_load(qapp, fresh_window, many_pages):
    window = fresh_window
    tab = open_partly(qapp, window, many_pages)
    window.rotate_pages([0, 1], 90)
    settle(qapp, 6000)
    assert window.pdf_doc.doc[0].rotation == 90
    assert tab.thumbnail_view.count() == 400


def test_undoing_while_the_thumbnails_load(qapp, fresh_window, many_pages):
    window = fresh_window
    tab = open_partly(qapp, window, many_pages)
    window.delete_pages([3])
    settle(qapp, 400)
    window.undo()
    settle(qapp, 6000)
    assert window.pdf_doc.page_count == 400
    assert tab.thumbnail_view.count() == 400


def test_one_edit_after_another_while_it_loads(qapp, fresh_window, many_pages):
    """Each edit replaces the thread; each replacement used to be a chance."""
    window = fresh_window
    tab = open_partly(qapp, window, many_pages, ms=250)
    for _ in range(4):
        window.delete_pages([0])
        settle(qapp, 300)
    settle(qapp, 6000)
    assert window.pdf_doc.page_count == 396
    assert tab.thumbnail_view.count() == 396


def test_closing_the_file_while_it_loads(qapp, fresh_window, many_pages):
    window = fresh_window
    open_partly(qapp, window, many_pages)
    window.close_file(confirm=False)
    settle(qapp, 800)
    assert window.pdf_doc is None


# ============================================ the document guards itself
def test_the_document_has_a_lock_the_thread_can_take(qapp, many_pages):
    """Two threads inside MuPDF at once is not something it survives."""
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(many_pages)
    try:
        assert doc.lock is not None
        with doc.lock:
            with doc.lock:           # re-entrant: the operations nest
                assert doc.page_count == 400
        with doc.editing():
            assert doc.page_count == 400
    finally:
        doc.close()
