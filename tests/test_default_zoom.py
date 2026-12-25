# -*- coding: utf-8 -*-
"""
A document opens at 100%.

It used to be fitted to the window width, so the same file showed a different
zoom on every machine and the zoom box reported an arbitrary number.

Design & development: Jaafer Sabah
"""


def open_doc(qapp, window, path):
    window.open_file(path)
    for _ in range(120):
        qapp.processEvents()
    return window


def test_document_opens_at_one_hundred_percent(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    assert abs(window.page_preview._zoom - 1.0) < 0.001


def test_zoom_box_says_one_hundred_percent(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    assert window.zoom_box.currentText() == "100%"


def test_second_document_also_opens_at_one_hundred(qapp, fresh_window,
                                                   multipage_pdf, sample_pdf):
    """A zoom left over from the previous file must not carry across."""
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window.page_preview.set_zoom(2.0)
    window._add_new_tab()
    open_doc(qapp, window, sample_pdf)
    assert abs(window.page_preview._zoom - 1.0) < 0.001


def test_fit_width_is_still_available(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window.fit_width()
    assert window.zoom_box.currentText() == "Fit width"


def test_double_click_returns_to_one_hundred(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    preview = window.page_preview
    preview._on_card_double_clicked(0)
    assert preview._zoom > 1.5
    preview._on_card_double_clicked(0)
    assert abs(preview._zoom - 1.0) < 0.001
