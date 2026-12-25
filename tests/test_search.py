# -*- coding: utf-8 -*-
"""Full-text search: the engine, and the find bar driving the viewer."""
import fitz
import pytest


# ----------------------------------------------------------------- engine
def test_search_page_finds_term(searchable_pdf):
    from core.search import search_page
    with fitz.open(searchable_pdf) as doc:
        rects = search_page(doc[0], "fox", match_case=False, whole_words=False)
    assert len(rects) == 1
    x0, y0, x1, y1 = rects[0]
    assert x1 > x0 and y1 > y0


def test_search_is_case_insensitive_by_default(searchable_pdf):
    from core.search import search_page
    with fitz.open(searchable_pdf) as doc:
        assert search_page(doc[0], "QUICK", False, False)


def test_match_case_narrows_results(searchable_pdf):
    from core.search import search_page
    with fitz.open(searchable_pdf) as doc:
        page = doc[0]
        insensitive = search_page(page, "the", False, False)
        sensitive = search_page(page, "The", True, False)
    assert len(insensitive) >= len(sensitive)


def test_missing_term_returns_nothing(searchable_pdf):
    from core.search import search_page
    with fitz.open(searchable_pdf) as doc:
        assert search_page(doc[0], "zzzznotpresent", False, False) == []


def test_empty_term_returns_nothing(searchable_pdf):
    from core.search import search_page
    with fitz.open(searchable_pdf) as doc:
        assert search_page(doc[0], "", False, False) == []


def test_context_snippet_surrounds_the_term():
    from core.search import _context_for
    text = "alpha beta gamma delta epsilon zeta eta theta"
    snippet = _context_for(text, "delta")
    assert "delta" in snippet


# ----------------------------------------------------------------- worker
def test_worker_reports_hits_across_pages(qapp, searchable_pdf):
    from core.search import SearchWorker

    hits, done = [], []
    worker = SearchWorker(searchable_pdf, "fox")
    worker.hit_found.connect(hits.append)
    worker.finished_search.connect(done.append)
    worker.start()

    for _ in range(400):
        qapp.processEvents()
        if done:
            break
        worker.wait(20)
    worker.wait(3000)

    assert done, "search never finished"
    # "fox" appears on page 1 and page 3
    assert done[0] == 2
    assert sorted({h.page for h in hits}) == [0, 2]


def test_worker_can_be_cancelled(qapp, multipage_pdf):
    from core.search import SearchWorker
    worker = SearchWorker(multipage_pdf, "Page")
    done = []
    worker.finished_search.connect(done.append)
    worker.start()
    worker.cancel()
    worker.wait(3000)
    for _ in range(50):
        qapp.processEvents()
    assert not worker.isRunning()


def wait_for_search(qapp, bar, timeout_ms=8000):
    """Block until the worker stops AND its queued signals are delivered.

    hit_found is emitted from the worker thread, so the hits only land in the
    bar once the event loop has been pumped after the thread finishes.
    """
    from PyQt6.QtCore import QElapsedTimer
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < timeout_ms:
        qapp.processEvents()
        worker = bar._worker
        if worker is None or not worker.isRunning():
            break
        worker.wait(20)
    # drain the queued hit_found / finished_search deliveries
    for _ in range(80):
        qapp.processEvents()


# ----------------------------------------------------------------- find bar
@pytest.fixture
def window_with_doc(qapp, fresh_window, searchable_pdf):
    main_window = fresh_window
    main_window.open_file(searchable_pdf)
    for _ in range(120):
        qapp.processEvents()
    return qapp, main_window


def test_ctrl_f_opens_the_bar(window_with_doc):
    qapp, window = window_with_doc
    bar = window._current_tab.search_bar
    assert bar.isVisible() is False
    window.show_find_bar()
    qapp.processEvents()
    assert bar.isVisible() is True


def test_search_populates_hits_and_highlights(window_with_doc):
    qapp, window = window_with_doc
    window.show_find_bar()
    bar = window._current_tab.search_bar
    bar.input.setText("fox")
    bar.run_search()

    wait_for_search(qapp, bar)

    assert len(bar._hits) == 2
    assert set(bar._by_page.keys()) == {0, 2}
    assert "of 2" in bar.lbl_count.text()


def test_stepping_wraps_around(window_with_doc):
    qapp, window = window_with_doc
    window.show_find_bar()
    bar = window._current_tab.search_bar
    bar.input.setText("fox")
    bar.run_search()
    wait_for_search(qapp, bar)

    assert bar._index == 0
    bar.next_hit()
    assert bar._index == 1
    bar.next_hit()
    assert bar._index == 0        # wraps
    bar.prev_hit()
    assert bar._index == 1


def test_no_results_message(window_with_doc):
    qapp, window = window_with_doc
    window.show_find_bar()
    bar = window._current_tab.search_bar
    bar.input.setText("zzzznotpresent")
    bar.run_search()
    wait_for_search(qapp, bar)
    assert bar.lbl_count.text() == "No results"
    assert bar._hits == []


def test_closing_clears_highlights(window_with_doc):
    qapp, window = window_with_doc
    window.show_find_bar()
    bar = window._current_tab.search_bar
    bar.input.setText("fox")
    bar.run_search()
    wait_for_search(qapp, bar)

    bar.close_bar()
    qapp.processEvents()
    assert bar.isVisible() is False
    assert bar._hits == []
    assert window._current_tab.page_preview._highlights == {}
